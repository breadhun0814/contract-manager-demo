"""Read-only installation diagnostics. Never load models or contact a provider."""
import argparse
from contextlib import closing
from importlib import metadata
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from urllib.parse import urlsplit


class DiagnosticError(ValueError):
    """A deliberate message safe to include in a local report."""


def dependencies(lockfile):
    missing, mismatched = [], []
    for line in lockfile.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        requirement, _, marker = line.partition(";")
        # Both project locks use only this platform marker. Do not eval text.
        if marker.strip() == 'sys_platform == "win32"' and sys.platform != "win32":
            continue
        if marker and marker.strip() != 'sys_platform == "win32"':
            raise DiagnosticError("지원하지 않는 잠금 파일의 환경 조건입니다.")
        name, separator, expected = requirement.strip().partition("==")
        if not separator or not name or not expected:
            raise DiagnosticError("패키지 잠금 형식을 확인하세요.")
        try:
            actual = metadata.version(name)
        except metadata.PackageNotFoundError:
            missing.append(name)
            continue
        if (actual if "+" in expected else actual.split("+", 1)[0]) != expected:
            mismatched.append({"package": name, "expected": expected, "installed": actual})
    return {"missing": missing, "mismatched": mismatched}


def frontend(root):
    folder = (root / "dist").resolve()
    index = folder / "index.html"
    if not index.is_file():
        raise DiagnosticError("배포 화면이 없습니다. setup-demo.ps1 -BuildFrontend -SetupOnly를 실행하세요.")
    assets = re.findall(r'(?:src|href)=[\"\']([^\"\']+)[\"\']', index.read_text(encoding="utf-8"))
    count = 0
    for address in assets:
        parsed = urlsplit(address)
        if parsed.scheme or parsed.netloc:
            raise DiagnosticError("배포 HTML에 외부 리소스가 있습니다. 로컬 빌드를 확인하세요.")
        file = (folder / parsed.path.lstrip("/")).resolve()
        if not file.is_relative_to(folder) or not file.is_file():
            raise DiagnosticError("배포 화면의 JS·CSS 파일이 없거나 허용 경로 밖에 있습니다.")
        count += 1
    if not count:
        raise DiagnosticError("배포 화면에 JS·CSS 연결이 없습니다.")
    return {"local_assets": count}


def database(url):
    try:
        from sqlalchemy.engine import make_url
    except ImportError:
        raise DiagnosticError("SQLite 진단 전에 코어 패키지를 설치하세요.") from None
    try:
        parsed = make_url(url)
    except Exception:
        raise DiagnosticError("DATABASE_URL 형식을 확인하세요.") from None
    if parsed.get_backend_name() == "postgresql":
        return "warn", {"kind": "postgresql", "detail": "접속하지 않았습니다. 대상 서버의 별도 검사가 필요합니다."}
    if parsed.get_backend_name() != "sqlite" or not parsed.database or parsed.query or parsed.database == ":memory:":
        raise DiagnosticError("진단할 파일 SQLite 경로 또는 PostgreSQL URL을 지정하세요.")
    file = Path(parsed.database).resolve()
    if not file.exists():
        return "warn", {"kind": "sqlite", "detail": "DB가 없습니다. 진단은 파일을 만들지 않습니다. manage.py upgrade를 실행하세요."}
    sidecars = [Path(str(file) + suffix) for suffix in ("-wal", "-shm", "-journal")]
    deferred = {"kind": "sqlite", "detail": "WAL·저널 또는 실행 중 변경이 있어 DB 검사를 보류했습니다. 앱을 정상 종료한 뒤 다시 진단하세요."}
    if any(path.exists() for path in sidecars):
        return "warn", deferred
    before = file.stat()
    try:
        # Even mode=ro can create WAL/SHM files. Inspect a stopped, journal-free
        # file with immutable=1 and defer if a writer appears during the check.
        with closing(sqlite3.connect(file.as_uri() + "?mode=ro&immutable=1", uri=True, timeout=2)) as connection:
            connection.execute("PRAGMA query_only=ON")
            if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise DiagnosticError("SQLite 읽기 검사에 실패했습니다. 백업을 확인하세요.")
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            required = {"users", "sessions", "contracts", "contract_access", "versions", "obligations", "jobs", "evidence_files", "business_calendars", "alembic_version"}
            if not required.issubset(tables):
                raise DiagnosticError("앱 테이블이 없거나 이전 스키마입니다. 백업 후 manage.py upgrade를 실행하세요.")
            revisions = connection.execute("SELECT version_num FROM alembic_version").fetchall()
            if revisions != [("0003",)]:
                raise DiagnosticError("지원 스키마 0003과 다릅니다. 백업 후 마이그레이션 상태를 확인하세요.")
    except sqlite3.Error:
        raise DiagnosticError("SQLite를 읽을 수 없습니다. 파일·권한·백업을 확인하세요.") from None
    after = file.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or any(path.exists() for path in sidecars):
        return "warn", deferred
    return "ok", {"kind": "sqlite", "schema": "0003", "quick_check": "ok", "read_only": True}


def model_files(path, *, adapter=False):
    root = Path(path).resolve()
    config_name = "adapter_config.json" if adapter else "config.json"
    try:
        config = json.loads((root / config_name).read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError
        weights = [file for pattern in ("*.safetensors", "*.bin") for file in root.glob(pattern)
                   if file.is_file() and file.stat().st_size > 0]
        if not weights or (not adapter and not any((root / name).is_file() for name in ("tokenizer.json", "tokenizer.model"))):
            raise ValueError
        for index in root.glob("*.index.json"):
            manifest = json.loads(index.read_text(encoding="utf-8"))
            mapping = manifest.get("weight_map") if isinstance(manifest, dict) else None
            if not isinstance(mapping, dict) or not mapping:
                raise ValueError
            for name in mapping.values():
                if not isinstance(name, str):
                    raise ValueError
                shard = (root / name).resolve()
                if not shard.is_relative_to(root) or not shard.is_file() or not shard.stat().st_size:
                    raise ValueError
    except (OSError, ValueError, TypeError):
        raise DiagnosticError("모델 설정·토크나이저·가중치 또는 분할 파일이 없습니다. 다운로드 경로와 파일을 확인하세요.") from None
    return {"weight_files": len(weights), "inference_checked": False}


def ocr_languages(env):
    tool = shutil.which(env.get("OCR_TESSERACT", "tesseract"))
    if not tool:
        raise DiagnosticError("Tesseract 실행 파일이 없습니다. OCR_TESSERACT를 확인하세요.")
    command = [str(Path(tool).resolve()), "--list-langs"]
    directory = env.get("OCR_TESSDATA") or None
    if directory:
        # Some Windows builds cannot enumerate an absolute non-ASCII path.
        command += ["--tessdata-dir", "."]
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=10, env=dict(env), cwd=directory, **flags)
    except (OSError, subprocess.TimeoutExpired):
        raise DiagnosticError("Tesseract 언어 목록을 읽지 못했습니다. 실행 경로·권한을 확인하세요.") from None
    # The header contains a filesystem path; never include it or stderr in the report.
    available = {line.strip() for line in result.stdout.splitlines()[1:] if re.fullmatch(r"[\w/+-]+", line.strip())}
    required = set(env.get("OCR_LANGUAGES", "kor+eng").split("+"))
    if result.returncode or not required or "" in required or not required.issubset(available):
        raise DiagnosticError("필요한 OCR 언어팩이 없습니다. OCR_TESSDATA와 OCR_LANGUAGES를 확인하세요.")
    return {"available_language_count": len(available), "required": sorted(required), "recognition_checked": False}


def collect(root=None, env=None, *, check_ocr=False):
    root = Path(root) if root is not None else Path(__file__).resolve().parent
    env = dict(os.environ) if env is None else env
    checks = []

    def result():
        return {"format": 1, "passed": not any(check["status"] == "error" for check in checks),
                "scope": "설치 사전 점검. 앱 실행·모델 추론·문서 정확도 검증과 구분합니다.",
                "warnings": sum(check["status"] == "warn" for check in checks),
                "read_only": True, "network_requests": False, "model_inference": False,
                "external_provider_enabled": env.get("AI_ALLOW_OPENAI") == "1", "checks": checks}

    def check(name, operation):
        try:
            result = operation()
            state, details = result if isinstance(result, tuple) else ("ok", result)
        except DiagnosticError as error:
            state, details = "error", {"detail": str(error)}
        except (OSError, ValueError):
            # Unexpected OS errors may contain private paths.
            state, details = "error", {"detail": "진단에 실패했습니다. 설치·파일·권한을 확인하세요."}
        checks.append({"name": name, "status": state, **details})

    checks.append({"name": "python", "status": "ok" if sys.version_info[:2] == (3, 12) else "error",
                   "version": ".".join(map(str, sys.version_info[:3])), "required": "3.12"})
    if sys.version_info[:2] != (3, 12):
        checks[0]["detail"] = "Python 3.12로 진단을 다시 실행하세요. 나머지 검사는 수행하지 않았습니다."
        return result()
    def packages(lock):
        result = dependencies(root / lock)
        return ("error" if result["missing"] or result["mismatched"] else "ok"), result
    check("core_packages", lambda: packages("requirements.lock"))
    check("frontend", lambda: frontend(root))
    check("database", lambda: database(env.get("DATABASE_URL", "sqlite:///contracts.sqlite")))
    model = env.get("AI_LOCAL_MODEL", "")
    if model:
        check("ml_packages", lambda: packages("requirements-ml.lock"))
        check("local_model", lambda: model_files(model))
        if env.get("AI_LOCAL_ADAPTER"):
            check("local_adapter", lambda: model_files(env["AI_LOCAL_ADAPTER"], adapter=True))
        if env.get("AI_LOCAL_EMBED_MODEL"):
            check("embedding_model", lambda: model_files(env["AI_LOCAL_EMBED_MODEL"]))
    else:
        checks.append({"name": "local_model", "status": "warn", "detail": "로컬 AI 미설정. 수동 검토·키워드 조회는 사용할 수 있습니다."})
    if check_ocr:
        check("ocr", lambda: ocr_languages(env))
    else:
        checks.append({"name": "ocr", "status": "warn", "detail": "미실행. --check-ocr로 언어팩을 확인하세요."})
    return result()


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="앱을 정상 종료한 뒤 실행하는 설치 진단. 계약 내용·키를 출력하지 않음")
    parser.add_argument("--check-ocr", action="store_true", help="로컬 Tesseract의 언어팩 목록 확인")
    parser.add_argument("--output", type=Path, help="새 UTF-8 JSON 파일로 저장. 기존 파일은 덮어쓰지 않음")
    args = parser.parse_args(argv)
    report = collect(check_ocr=args.check_ocr)
    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        try:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8", newline="\n") as output:
                output.write(encoded)
        except OSError:
            parser.error("진단 출력 경로를 확인하세요. 기존 파일은 덮어쓰지 않습니다.")
    print(encoded, end="")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
