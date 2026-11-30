"""Kill only an owned synthetic server, then resume real local analysis in Chrome."""
import argparse
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import httpx

from manage import create_user
from store import configure, transaction
from tests.runtime_metadata import source_metadata


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--embed-model", type=Path, required=True)
    parser.add_argument("--browser", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("runs/crash-recovery.json"))
    parser.add_argument("--checkpoint-stage", choices=("early", "after-index"), default="after-index")
    args = parser.parse_args()
    report = {"synthetic": True, "real_local_models": True, "passed": False,
              **source_metadata(__file__),
              "requested_checkpoint_stage": args.checkpoint_stage,
              "purpose": "Owned process interruption and durable analysis resume, not model accuracy."}
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    logs = args.output.with_suffix("")
    logs.mkdir(exist_ok=True)
    scratch = Path("runs/crash-workspaces").resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    try:
        with TemporaryDirectory(prefix="synthetic-", dir=scratch) as directory:
            folder = Path(directory).resolve()
            if not folder.is_relative_to(scratch):
                raise RuntimeError("합성 중단 검증 경로를 확인하세요.")
            database, checkpoint, index = folder / "database.sqlite", folder / "analysis.sqlite", folder / "qdrant"
            url = "sqlite:///" + database.as_posix()
            env = dict(os.environ, DATABASE_URL=url, ENABLE_DEMO="0", AI_CHECKPOINT_PATH=str(checkpoint),
                       AI_INDEX_PATH=str(index), AI_LOCAL_MODEL=str(args.model.resolve()),
                       AI_LOCAL_ADAPTER=str(args.adapter.resolve()), AI_LOCAL_EMBED_MODEL=str(args.embed_model.resolve()),
                       AI_LOCAL_DEVICE="cpu", AI_EXTRACTION_MODE="spans", AI_ALLOW_OPENAI="0",
                       HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", OMP_NUM_THREADS="4", MKL_NUM_THREADS="4",
                       PYTHONUTF8="1", TEST_BASE_URL=origin, TEST_BROWSER_PATH=str(args.browser.resolve()))
            with (logs / "upgrade.log").open("w", encoding="utf-8") as stream:
                subprocess.run([sys.executable, "manage.py", "upgrade"], env=env, stdout=stream,
                               stderr=subprocess.STDOUT, check=True, timeout=30, **flags)
            engine = configure(url)
            try:
                with transaction(engine) as connection:
                    create_user(connection, "fiction", "synthetic-recovery-password", "reviewer")
            finally:
                engine.dispose()

            def stop(process):
                if process.poll() is None:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=True,
                                       stdout=subprocess.DEVNULL, **flags)
                    else:
                        process.kill()
                process.wait(timeout=15)

            @contextmanager
            def server(name):
                with (logs / (name + ".log")).open("w", encoding="utf-8") as stream:
                    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "api:app", "--host", "127.0.0.1",
                                                "--port", str(port), "--ws", "none", "--no-access-log"],
                                               env=env, stdout=stream, stderr=subprocess.STDOUT, **flags)
                    try:
                        for _ in range(160):
                            if process.poll() is not None:
                                raise RuntimeError(name + " 서버가 종료됐습니다.")
                            try:
                                if httpx.get(origin, timeout=1).status_code == 200:
                                    break
                            except httpx.HTTPError:
                                time.sleep(.25)
                        else:
                            raise TimeoutError(name + " 서버 준비 시간 초과")
                        yield process
                    finally:
                        stop(process)

            def login(client):
                response = client.post("/api/login", json={"name": "fiction", "password": "synthetic-recovery-password"})
                response.raise_for_status()
                client.headers["Authorization"] = "Bearer " + response.json()["token"]

            with server("interrupted") as process, httpx.Client(base_url=origin, timeout=30) as client:
                login(client)
                raw = "가상의 운영자는 2035-01-09까지 목록을 제출한다."
                response = client.post("/api/contracts", data={"info": json.dumps({"title": "가상 강제 종료 재개"})},
                                       files={"file": ("synthetic.txt", raw.encode())})
                response.raise_for_status()
                contract, version = response.json()["id"], response.json()["version"]
                queued = client.post(f"/api/versions/{version}/analyze", json={"background": True})
                assert queued.status_code == 202, queued.text
                # Observe persisted graph steps and an unfinished job before terminating the owned process.
                until = time.monotonic() + 90
                while time.monotonic() < until:
                    state = client.get(f"/api/versions/{version}/analysis-status").json()
                    if state["job"]["state"] == "waiting":
                        raise RuntimeError("모델이 중단 지점 확인 전에 완료됐습니다.")
                    count = 0
                    if checkpoint.is_file():
                        try:
                            with closing(sqlite3.connect(checkpoint.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
                                count = db.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0]
                        except sqlite3.OperationalError:
                            pass
                    minimum = 4 if args.checkpoint_stage == "after-index" else 3
                    indexed = any((index / "collection").glob("contract_*"))
                    if (state["job"]["state"] == "running" and count >= minimum and (index / "meta.json").is_file()
                            and (args.checkpoint_stage == "early" or indexed)):
                        report.update(checkpoints_before_kill=count, job_before_kill="running", owned_server_interrupted=True)
                        report["index_collection_existed_before_kill"] = indexed
                        stop(process)
                        break
                    time.sleep(.05)
                else:
                    raise TimeoutError("분석 중단 지점을 확인하지 못했습니다.")
            with server("resumed"), httpx.Client(base_url=origin, timeout=30) as client:
                login(client)
                status = client.get(f"/api/versions/{version}/analysis-status").json()
                assert status["job"]["state"] == "running" and status["active"] is False, status
                report["restart_detected_inactive_running_job"] = True
                with (logs / "chrome.log").open("w", encoding="utf-8") as stream:
                    subprocess.run(["node", "tests/crash_recovery_browser.mjs"], env=env, stdout=stream,
                                   stderr=subprocess.STDOUT, check=True, timeout=180, **flags)
                detail = client.get(f"/api/contracts/{contract}").json()["versions"][0]
                item, = detail["obligations"]
                assert item["state"] == "approved" and detail["job"]["state"] == "finished", detail
                assert item["schedule"]["dates"] == ["2035-01-09"], item
                downloaded = client.get(f"/api/versions/{version}/original")
                downloaded.raise_for_status()
                assert downloaded.content == raw.encode()
                report.update(candidate_count=1, final_job="finished", chrome_resumed_and_approved=True,
                              original_sha256=hashlib.sha256(downloaded.content).hexdigest())
        report.update(passed=True, temporary_stores_removed=True, servers_stopped=True)
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
        raise
    finally:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
