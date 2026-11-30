"""Observe real-model admission limits and deduplication with synthetic contracts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import torch

from manage import purge
from store import configure, transaction
from tests.restore_rehearsal import open_workspace
from tests.runtime_metadata import source_metadata


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--embed-model", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("runs/queue-model.json"))
    args = parser.parse_args()
    torch.set_num_threads(4)
    os.environ.update(AI_LOCAL_ADAPTER=str(args.adapter.resolve()), AI_LOCAL_EMBED_MODEL=str(args.embed_model.resolve()),
                      AI_LOCAL_DEVICE="cpu", AI_EXTRACTION_MODE="spans", AI_ALLOW_OPENAI="0",
                      HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    scratch = Path("runs/queue-workspaces").resolve()
    scratch.mkdir(exist_ok=True)
    report = {"synthetic": True, "real_local_models": True, "purpose": "Admission and lifecycle, not throughput or model accuracy.",
              **source_metadata(__file__), "passed": False, "threads": 4}
    started = monotonic()
    try:
        with TemporaryDirectory(prefix="synthetic-", dir=scratch) as directory:
            folder = Path(directory).resolve()
            assert folder.is_relative_to(scratch)
            engine = configure("sqlite:///" + (folder / "database.sqlite").as_posix())
            try:
                with open_workspace(folder, str(args.model.resolve()), initialize=True) as client:
                    rows = []
                    for number in range(9):
                        raw = "가상의 운영자는 2035-01-09까지 목록을 제출한다."
                        response = client.post("/api/contracts", data={"info": json.dumps({"title": f"가상 대기열 {number}"})},
                                               files={"file": ("synthetic.txt", raw.encode())})
                        response.raise_for_status()
                        rows.append((response.json()["id"], response.json()["version"]))

                    def analyze(version):
                        return client.post(f"/api/versions/{version}/analyze", json={"background": True})

                    def status(version):
                        response = client.get(f"/api/versions/{version}/analysis-status")
                        response.raise_for_status()
                        return response.json()

                    with ThreadPoolExecutor(max_workers=8) as pool:
                        futures = [pool.submit(analyze, version) for _, version in rows[:8]]
                        until = monotonic() + 30
                        while monotonic() < until:
                            active = [status(version)["active"] for _, version in rows[:8]]
                            if all(active):
                                break
                            sleep(.02)
                        else:
                            raise RuntimeError("실제 대기열 8건의 동시 활성 상태를 관찰하지 못했습니다.")
                        overflow = analyze(rows[8][1])
                        assert overflow.status_code == 503, overflow.text
                        assert status(rows[8][1])["job"] is None
                        duplicate = analyze(rows[0][1])
                        assert duplicate.status_code == 200 and duplicate.json()["active"], duplicate.text
                        report.update(observed_active=8, overflow_status=503, duplicate_status=200)
                        for future in futures:
                            response = future.result(timeout=180)
                            assert response.status_code == 202, response.text
                    for _, version in rows[:8]:
                        current = status(version)
                        assert current["job"]["state"] == "waiting" and not current["active"], current
                    admitted = analyze(rows[8][1])
                    assert admitted.status_code == 202, admitted.text
                    report["admitted_after_capacity_released"] = True
                    for contract, version in rows:
                        detail = client.get(f"/api/contracts/{contract}").json()["versions"][0]
                        item, = detail["obligations"]
                        approved = client.post(f"/api/obligations/{item['id']}/review", json={
                            "state": "approved", "revision": item["revision"], "note": "합성 대기열 결과의 원문 대조"})
                        approved.raise_for_status()
                        assert approved.json()["schedule"]["dates"] == ["2035-01-09"]
                        finished = client.post(f"/api/versions/{version}/finish-review", json={})
                        finished.raise_for_status()
                        assert status(version)["job"]["state"] == "finished"
                    for contract, _ in rows:
                        with transaction(engine) as connection:
                            removed = purge(connection, contract, str(contract))
                        assert removed["qdrant_collections"] == 1, removed
                    assert client.get("/api/contracts").json() == []
                    report.update(completed_analyses=9, candidate_count=9, duplicate_candidates=0, deleted_contracts=9)
            finally:
                engine.dispose()
        report.update(passed=True, temporary_stores_removed=True)
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
        raise
    finally:
        report["elapsed_seconds"] = round(monotonic() - started, 3)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
