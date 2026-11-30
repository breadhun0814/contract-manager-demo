"""Back up local application stores while the app is stopped."""
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
from contextlib import closing, nullcontext
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

from sqlalchemy.engine import make_url
import portalocker


MANIFEST = "manifest.json"
PRIMARY = "database.sqlite"
CHECKPOINT = "analysis.sqlite"
INDEX = "qdrant"
FORMAT_VERSION = 1
BUFFER_SIZE = 1024 * 1024
WINDOWS_RESERVED = re.compile(r"(?i)^(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\.|$)")


def sqlite_path(url):
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite" or not parsed.database or parsed.query or parsed.database == ":memory:":
        raise ValueError("백업은 파일 경로를 지정한 SQLite DATABASE_URL에서만 지원합니다.")
    return Path(parsed.database).resolve()


def snapshot_sqlite(source, destination):
    if not source.is_file():
        raise ValueError(f"SQLite 파일을 찾을 수 없습니다. {source.name}")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=5)) as current:
        with closing(sqlite3.connect(destination)) as copy:
            current.backup(copy, pages=256)
            if copy.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError(f"SQLite 복사본 검사에 실패했습니다. {source.name}")


def digest_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def index_files(index):
    if not index.exists():
        return []
    if not index.is_dir() or index.is_symlink() or index.is_junction():
        raise ValueError("Qdrant 인덱스 폴더를 확인하세요.")
    if not (index / "meta.json").is_file() and any(index.iterdir()):
        raise ValueError("설정한 폴더에 Qdrant 인덱스 메타데이터가 없습니다.")
    result = []
    for path in index.rglob("*"):
        if path.is_symlink() or path.is_junction():
            raise ValueError("Qdrant 인덱스 안의 링크는 백업에 포함할 수 없습니다.")
        if path.is_file() and path.name != ".lock":
            result.append((path, f"{INDEX}/{path.relative_to(index).as_posix()}"))
    return sorted(result, key=lambda item: item[1])


def backup_local(archive, url, checkpoint, index):
    archive = Path(archive).absolute()
    database = sqlite_path(url)
    checkpoint = Path(checkpoint).resolve()
    index = Path(index).absolute()
    if archive.resolve().is_relative_to(index.resolve()):
        raise ValueError("백업 ZIP은 Qdrant 인덱스 폴더 밖에 저장하세요.")
    if database == checkpoint:
        raise ValueError("앱 DB와 분석 체크포인트는 서로 다른 SQLite 파일이어야 합니다.")
    if archive.exists() or archive.is_symlink() or not archive.parent.is_dir():
        raise ValueError("기존 파일과 겹치지 않는 백업 ZIP 경로를 지정하세요.")
    lockfile = index / ".lock"
    if lockfile.is_symlink():
        raise ValueError("Qdrant 인덱스 안의 링크는 백업에 포함할 수 없습니다.")
    lock = portalocker.Lock(lockfile, mode="rb+", timeout=0, fail_when_locked=True) if lockfile.is_file() else nullcontext()
    try:
        with lock:
            return write_archive(archive, database, checkpoint, index)
    except portalocker.exceptions.LockException as exc:
        raise ValueError("Qdrant를 사용 중입니다. 앱을 중지하고 다시 백업하세요.") from exc


def write_archive(archive, database, checkpoint, index):
    with TemporaryDirectory(dir=archive.parent) as directory:
        work = Path(directory)
        snapshot_sqlite(database, work / PRIMARY)
        entries = [(work / PRIMARY, PRIMARY)]
        if checkpoint.exists():
            snapshot_sqlite(checkpoint, work / CHECKPOINT)
            entries.append((work / CHECKPOINT, CHECKPOINT))
        entries.extend(index_files(index))
        manifest = {"format": FORMAT_VERSION, "files": {
            name: {"sha256": digest_file(path), "bytes": path.stat().st_size} for path, name in entries}}
        temporary = work / "snapshot.zip"
        with ZipFile(temporary, "w", compression=ZIP_DEFLATED) as package:
            package.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
            for path, name in entries:
                package.write(path, name)
        # Exclusive creation prevents overwriting an existing archive, even after a concurrent backup.
        with temporary.open("rb") as source, archive.open("xb") as destination:
            try:
                shutil.copyfileobj(source, destination, length=BUFFER_SIZE)
            except BaseException:
                destination.close()
                archive.unlink(missing_ok=True)
                raise
    return manifest


def package_entries(package):
    members = package.infolist()
    names = {entry.filename for entry in members}
    if len(names) != len(members) or MANIFEST not in names or PRIMARY not in names:
        raise ValueError("필수 파일이 없거나 같은 이름의 항목이 여러 개 있습니다.")
    if any(entry.flag_bits & 1 or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED) for entry in members):
        raise ValueError("백업 ZIP은 암호화하지 않은 저장·Deflate 압축 형식이어야 합니다.")
    if package.getinfo(MANIFEST).file_size > BUFFER_SIZE:
        raise ValueError("백업 목록 크기 제한을 초과했습니다.")
    manifest = json.loads(package.read(MANIFEST))
    files = manifest.get("files") if isinstance(manifest, dict) else None
    if (not isinstance(files, dict) or type(manifest.get("format")) is not int
            or manifest["format"] != FORMAT_VERSION or names != {MANIFEST, *files}):
        raise ValueError("지원하는 백업 형식이 아니거나 백업 목록이 일치하지 않습니다.")
    seen = set()
    normalized_names = {name.casefold() for name in names}
    for entry in members:
        name = entry.filename
        path = PurePosixPath(name)
        if (name != path.as_posix() or name in seen or entry.is_dir()
                or "\\" in name or ":" in name or any(part in ("..", ".") for part in path.parts)
                or stat.S_ISLNK(entry.external_attr >> 16)
                or (name not in (PRIMARY, CHECKPOINT, MANIFEST) and not name.startswith(INDEX + "/"))):
            raise ValueError("백업 ZIP에 허용하지 않는 파일 경로가 있습니다.")
        # Avoid collisions on Windows and reject components that Windows rewrites.
        normalized = name.casefold()
        if (normalized in seen or any(parent.as_posix().casefold() in normalized_names for parent in path.parents)
                or any(
            part.endswith((".", " ")) or WINDOWS_RESERVED.match(part)
            or any(ord(char) < 32 or char in '<>\x22|?*' for char in part)
            for part in path.parts
        )):
            raise ValueError("백업 ZIP에 충돌하는 파일 경로가 있습니다.")
        seen.add(normalized)
        if name == MANIFEST:
            continue
        record = files[name]
        if (not isinstance(record, dict) or type(record.get("bytes")) is not int
                or record["bytes"] != entry.file_size or not isinstance(record.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])):
            raise ValueError("백업 파일의 크기 또는 검증 정보가 일치하지 않습니다.")
    return manifest


def restore_local(archive, destination):
    destination = Path(destination).absolute()
    if destination.exists() or destination.is_symlink() or not destination.parent.is_dir():
        raise ValueError("복원 위치로 존재하지 않는 새 폴더를 지정하세요.")
    try:
        with ZipFile(archive) as package, TemporaryDirectory(dir=destination.parent) as directory:
            manifest = package_entries(package)
            stage = Path(directory) / "restored"
            stage.mkdir()
            for name, record in manifest["files"].items():
                output = stage.joinpath(*PurePosixPath(name).parts)
                output.parent.mkdir(parents=True, exist_ok=True)
                with package.open(name) as source, output.open("xb") as stream:
                    shutil.copyfileobj(source, stream, length=BUFFER_SIZE)
                if record["sha256"] != digest_file(output):
                    raise ValueError("백업 파일의 체크섬 검증에 실패했습니다.")
            for filename in (PRIMARY, CHECKPOINT):
                sqlite = stage / filename
                if sqlite.is_file():
                    with closing(sqlite3.connect(sqlite.as_uri() + "?mode=ro", uri=True)) as connection:
                        if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                            raise ValueError("복원한 SQLite 파일 검사에 실패했습니다.")
            # Checksums above cover the archived bytes. Only the verified copy is changed:
            # a restored installation keeps accounts, but must issue new login sessions.
            with closing(sqlite3.connect(stage / PRIMARY)) as connection, connection:
                if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions' COLLATE NOCASE").fetchone():
                    connection.execute("DELETE FROM sessions")
            if destination.exists():
                raise ValueError("복원 대상 폴더가 이미 존재합니다.")
            stage.rename(destination)
    except (BadZipFile, json.JSONDecodeError, sqlite3.DatabaseError) as exc:
        raise ValueError("백업 ZIP 또는 SQLite 파일이 손상되었습니다.") from exc
    return manifest


def snapshot_from_environment(archive):
    return backup_local(archive, os.getenv("DATABASE_URL", "sqlite:///contracts.sqlite"),
                        os.getenv("AI_CHECKPOINT_PATH", "runs/analysis.sqlite"),
                        os.getenv("AI_INDEX_PATH", "runs/qdrant"))
