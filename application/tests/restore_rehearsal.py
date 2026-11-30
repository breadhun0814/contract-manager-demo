"""Rehearse a stopped SQLite, LangGraph and Qdrant backup with fictional data."""
import argparse
import json
import os
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from api import create_app
from manage import create_user
from sqlite_snapshot import backup_local, restore_local
from store import configure, transaction
from tests.test_workflow import SimulatedModel


@contextmanager
def open_workspace(folder, model_path, initialize=False):
    url = f"sqlite:///{(folder / 'database.sqlite').as_posix()}"
    env = {
        "DATABASE_URL": url,
        "AI_CHECKPOINT_PATH": str(folder / "analysis.sqlite"),
        "AI_INDEX_PATH": str(folder / "qdrant"),
        "AI_LOCAL_MODEL": model_path,
        "AI_ALLOW_OPENAI": "0",
    }
    with patch.dict(os.environ, env):
        engine = configure(url)
        try:
            if initialize:
                command.upgrade(Config("alembic.ini"), "head")
                with transaction(engine) as conn:
                    create_user(conn, "fiction", "local-rehearsal-password", "reviewer")
            with TestClient(create_app(engine)) as client:
                login = client.post("/api/login", json={"name": "fiction", "password": "local-rehearsal-password"})
                login.raise_for_status()
                client.headers["Authorization"] = "Bearer " + login.json()["token"]
                yield client
        finally:
            engine.dispose()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--real-model", action="store_true",
                        help="Use the local Qwen and E5 paths in the launch environment.")
    parser.add_argument("--threads", type=int, default=4,
                        help="CPU inference threads for --real-model (1-32, default 4).")
    config = parser.parse_args()
    model_path = os.getenv("AI_LOCAL_MODEL", "") if config.real_model else ""
    if config.real_model and not model_path:
        parser.error("--real-model requires AI_LOCAL_MODEL and the local model configuration.")
    if not 1 <= config.threads <= 32:
        parser.error("--threads must be between 1 and 32.")
    if config.real_model:
        import torch
        torch.set_num_threads(config.threads)
        os.environ.setdefault("AI_EXTRACTION_MODE", "spans")
        print(f"Real-model rehearsal: mode={os.environ['AI_EXTRACTION_MODE']}, threads={config.threads}.", flush=True)
    with TemporaryDirectory() as serial:
        source = Path(serial) / "before"
        source.mkdir()
        target = Path(serial) / "after"
        raw = ("가상의 운영자는 2035-01-09까지 목록을 제출한다." if config.real_model
               else "구매자는 2032-02-29까지 대금을 지급한다.")
        date = "2035-01-09" if config.real_model else "2032-02-29"
        query = "목록 제출 날짜는?" if config.real_model else "대금 조항"
        proof = "가상 증빙 원본".encode()
        opts = {"provider": "local", "ready": True, "external": False}
        with ExitStack() as mocks:
            if not config.real_model:
                mocks.enter_context(patch("ai_routes.settings", return_value=opts))
                mocks.enter_context(patch("ai_routes.provider", return_value=SimulatedModel()))
            with open_workspace(source, model_path, initialize=True) as client:
                response = client.post("/api/contracts", data={"info": json.dumps({"title": "가상 복원"})},
                                       files={"file": ("source.txt", raw.encode())})
                response.raise_for_status()
                contract, version = response.json().values()
                doc = f"/api/versions/{version}"
                first = client.post(doc + "/obligations", json={
                    "party": "가상 담당자", "action": "기존 처리 기록", "rule": {"kind": "fixed", "date": date},
                    "refs": [{"id": 1, "quote": raw}],
                })
                first.raise_for_status()
                first_obligation = f"/api/obligations/{first.json()['id']}"
                approval = client.post(first_obligation + "/review",
                                       json={"state": "approved", "revision": 1, "note": "복제 전 확인"})
                approval.raise_for_status()
                evidence = client.post(first_obligation + "/progress-with-file",
                    data={"info": json.dumps({"state": "done", "revision": approval.json()["revision"], "note": "복제 전 증빙"})},
                    files={"file": ("previous.txt", proof)})
                evidence.raise_for_status()
                previous_file = evidence.json()["history"][-1]["attachment"]["id"]
                analysis = client.post(doc + "/analyze", json={})
                if analysis.is_error:
                    status = client.get(doc + "/analysis-status").json()
                    raise RuntimeError(f"Analysis failed: HTTP {analysis.status_code}, {analysis.text}; job={status}")
                analysis.raise_for_status()
                detail = client.get(f"/api/contracts/{contract}").json()["versions"][0]
                assert detail["job"]["state"] == "waiting"
                assert detail["obligations"]
            assert (source / "analysis.sqlite").is_file()
            assert (source / "qdrant" / "meta.json").is_file()
            backup = source.parent / "fiction.contract-backup.zip"
            manifest = backup_local(backup, f"sqlite:///{(source / 'database.sqlite').as_posix()}",
                                    source / "analysis.sqlite", source / "qdrant")
            assert {"database.sqlite", "analysis.sqlite", "qdrant/meta.json"}.issubset(manifest["files"])
            assert restore_local(backup, target) == manifest
            with open_workspace(target, model_path) as client:
                assert client.get(doc + "/original").content == raw.encode()
                assert client.get(first_obligation + f"/evidence/{previous_file}").content == proof
                restored = client.get(f"/api/contracts/{contract}").json()["versions"][0]
                assert restored["job"]["state"] == "waiting"
                item, = [candidate for candidate in restored["obligations"] if candidate["state"] == "candidate"]
                obligation = f"/api/obligations/{item['id']}"
                result = client.put(obligation, json={**item["data"], "revision": item["revision"],
                                                      "rule": {"kind": "fixed", "date": date}})
                result.raise_for_status()
                result = client.post(obligation + "/review", json={"state": "approved",
                                     "revision": result.json()["revision"], "note": "복원 후 원문 확인"})
                result.raise_for_status()
                finished = client.post(doc + "/finish-review", json={})
                assert finished.json()["state"] == "finished", finished.text
                result = client.post(obligation + "/progress-with-file",
                    data={"info": json.dumps({"state": "done", "revision": result.json()["revision"],
                                              "note": "복원 후 완료"})},
                    files={"file": ("proof.txt", proof)})
                result.raise_for_status()
                attachment = result.json()["history"][-1]["attachment"]["id"]
                assert client.get(obligation + f"/evidence/{attachment}").content == proof
                answer = client.post(doc + "/ask", json={"text": query}).json()
                assert answer["verified_answer"]
                if config.real_model:
                    assert answer["answer"] == date + "까지", answer
        mode = "real local model" if config.real_model else "simulated model"
        print(f"PASS ({mode}): copied SQLite, LangGraph and Qdrant while stopped; verified original, graph resume, RAG and file writes after restore.")


if __name__ == "__main__":
    main()
