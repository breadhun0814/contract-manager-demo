"""Run the suite against a new, password-protected loopback PostgreSQL cluster."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bin-dir", type=Path, required=True, help="Directory containing initdb, pg_ctl and createdb.")
    parser.add_argument("--log-dir", type=Path, default=Path("runs/postgres-check"))
    args = parser.parse_args()
    binaries = args.bin_dir.resolve()
    suffix = ".exe" if os.name == "nt" else ""
    commands = {name: binaries / (name + suffix) for name in ("initdb", "pg_ctl", "createdb", "postgres")}
    if not all(path.is_file() for path in commands.values()):
        parser.error("--bin-dir에 PostgreSQL 실행 파일이 필요합니다.")
    logs = args.log_dir.resolve()
    logs.mkdir(parents=True, exist_ok=True)
    scratch = Path("runs/postgres-clusters").resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    version = subprocess.check_output([str(commands["postgres"]), "--version"], text=True, **flags).strip()
    with TemporaryDirectory(prefix="contract-test-", dir=scratch) as directory:
        owned = Path(directory).resolve()
        if not owned.is_relative_to(scratch):
            raise RuntimeError("임시 PostgreSQL 경로를 확인하세요.")
        cluster = owned / "cluster"
        password = secrets.token_hex(24)
        password_file = owned / "test-password.txt"
        password_file.write_text(password + "\n", encoding="ascii")
        env = dict(os.environ, PGPASSWORD=password, PYTHONUTF8="1")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with (logs / "cluster-commands.log").open("w", encoding="utf-8") as output:
            def run(name, arguments, *, check=True):
                return subprocess.run([str(commands[name]), *arguments], env=env, stdout=output,
                                      stderr=subprocess.STDOUT, timeout=90, check=check, **flags)
            try:
                run("initdb", ["-D", str(cluster), "-U", "contract_test", "-A", "scram-sha-256",
                               "--pwfile", str(password_file), "--encoding=UTF8", "--no-locale"])
                password_file.unlink()
                run("pg_ctl", ["-D", str(cluster), "-l", str(logs / "server.log"),
                               "-o", f"-h 127.0.0.1 -p {port}", "-w", "start"])
                run("createdb", ["-h", "127.0.0.1", "-p", str(port), "-U", "contract_test", "contract_test"])
                env["CONTRACT_TEST_POSTGRES_URL"] = f"postgresql+psycopg://contract_test:{password}@127.0.0.1:{port}/contract_test"
                with (logs / "tests.log").open("w", encoding="utf-8") as tests:
                    result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                                            env=env, stdout=tests, stderr=subprocess.STDOUT, timeout=600, **flags)
            finally:
                if (cluster / "postmaster.pid").is_file():
                    run("pg_ctl", ["-D", str(cluster), "-m", "fast", "-w", "stop"])
                if (cluster / "postmaster.pid").exists():
                    raise RuntimeError("임시 PostgreSQL 서버 종료를 확인하세요.")
        text = (logs / "tests.log").read_text(encoding="utf-8")
        count = re.search(r"Ran (\d+) tests", text)
        report = {"synthetic": True, "server": version, "authentication": "scram-sha-256",
                  "host": "127.0.0.1", "tests": int(count[1]) if count else None,
                  "returncode": result.returncode, "server_stopped": True,
                  "real_ocr_enabled": env.get("OCR_TEST_REAL") == "1"}
        (logs / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False))
        if result.returncode:
            print("\n".join(text.splitlines()[-25:]))
        return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
