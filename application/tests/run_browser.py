"""Run the browser workflow with isolated SQLite data and an ephemeral loopback server."""
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen

def main():
    with TemporaryDirectory() as directory:
        root = Path(directory).as_posix()
        env = dict(os.environ, DATABASE_URL=f"sqlite:///{root}/browser.sqlite",
                   ENABLE_DEMO="1", AI_ALLOW_OPENAI="0", PYTHONUTF8="1",
                   AI_CHECKPOINT_PATH=root+"/graph.sqlite", AI_INDEX_PATH=root+"/qdrant")
        if env.get("TEST_REAL_ANALYSIS") != "1":
            env["AI_LOCAL_MODEL"] = ""
        for command in ("upgrade", "seed-demo"):
            subprocess.run([sys.executable, "manage.py", command], env=env, check=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        env["TEST_BASE_URL"] = origin
        with subprocess.Popen([sys.executable, "-m", "uvicorn", "api:app",
                               "--host", "127.0.0.1", "--port", str(port),
                               "--ws", "none", "--no-access-log"], env=env) as server:
            try:
                for _ in range(120):
                    if server.poll() is not None:
                        raise RuntimeError("테스트 서버가 종료됐습니다.")
                    try:
                        with urlopen(origin, timeout=1) as response:
                            if response.status == 200:
                                break
                    except OSError:
                        time.sleep(.25)
                else:
                    raise RuntimeError("테스트 서버가 준비되지 않았습니다.")
                subprocess.run(["node", "tests/browser.mjs"], env=env, check=True)
            finally:
                if server.poll() is None:
                    if os.name == "nt":
                        # A venv's Windows launcher may own the actual Python server as a child.
                        # Stop that tree before TemporaryDirectory tries to delete SQLite files.
                        subprocess.run(["taskkill", "/PID", str(server.pid), "/T", "/F"],
                                       check=True, stdout=subprocess.DEVNULL)
                    else:
                        server.terminate()
                server.wait(timeout=10)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

