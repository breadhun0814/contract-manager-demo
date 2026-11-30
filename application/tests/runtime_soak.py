"""Repeat a known synthetic lifecycle with real local models and record resource use."""
import argparse
import gc
import json
import os
from pathlib import Path
from contextlib import closing
import sqlite3
from time import perf_counter
from tempfile import TemporaryDirectory

import psutil
import torch
from qdrant_client import QdrantClient
from sqlalchemy import select

from manage import purge
from store import configure, transaction, versions
from tests.restore_rehearsal import open_workspace
from tests.runtime_metadata import source_metadata


def resources():
    process = psutil.Process()
    return {"rss_mib": round(process.memory_info().rss / 2**20, 2),
            "handles": process.num_handles() if os.name == "nt" else process.num_fds()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--embed-model", type=Path, required=True)
    parser.add_argument("--cycles", type=int, default=100)
    parser.add_argument("--max-seconds", type=int, default=3600)
    parser.add_argument("--retain-contracts", type=int, default=0,
                        help="Keep 0-50 completed synthetic contracts until later cycles evict them.")
    parser.add_argument("--replace-previous", action="store_true",
                        help="Also replace a previous approved version after confirming a later OCR correction.")
    parser.add_argument("--output", type=Path, default=Path("runs/runtime-soak.json"))
    args = parser.parse_args()
    if not 1 <= args.cycles <= 1000 or not 1 <= args.max_seconds <= 7200:
        parser.error("--cycles 1-1000, --max-seconds 1-7200을 지정하세요.")
    if not 0 <= args.retain_contracts <= 50:
        parser.error("--retain-contracts는 0-50을 지정하세요.")
    torch.set_num_threads(4)
    os.environ.update(AI_LOCAL_ADAPTER=str(args.adapter.resolve()), AI_LOCAL_EMBED_MODEL=str(args.embed_model.resolve()),
                      AI_LOCAL_DEVICE="cpu", AI_EXTRACTION_MODE="spans", AI_ALLOW_OPENAI="0",
                      HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    records = []
    started = perf_counter()
    report = {"synthetic": True, "real_local_models": True, "synthetic_ocr_metadata": True,
              "purpose": "Repeated lifecycle/resource stability, not extraction or enterprise-contract accuracy.",
              "requested_cycles": args.cycles, "max_seconds": args.max_seconds, "threads": 4,
              "torch": torch.__version__, "device": "cpu", "model": str(args.model), "adapter": str(args.adapter),
              "embedding": str(args.embed_model), "query_abstentions": 0, "completed_cycles": 0,
              "retained_contract_limit": args.retain_contracts, "peak_live_contracts": 0, "deleted_contracts": 0,
              "version_replacement_enabled": args.replace_previous, "version_replacement_cycles": 0,
              "replacement_review_retry_cycles": 0,
              **source_metadata(__file__),
              "resources_before_models": resources(), "records": records, "passed": False}
    scratch = Path("runs/soak-workspaces").resolve()
    scratch.mkdir(parents=True, exist_ok=True)

    def save():
        report["elapsed_seconds"] = round(perf_counter() - started, 3)
        temporary = args.output.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)

    try:
        with TemporaryDirectory(prefix="synthetic-", dir=scratch) as directory:
            folder = Path(directory).resolve()
            if not folder.is_relative_to(scratch):
                raise RuntimeError("합성 검증 경로를 확인하세요.")
            engine = configure(f"sqlite:///{(folder / 'database.sqlite').as_posix()}")
            try:
                with open_workspace(folder, str(args.model.resolve()), initialize=True) as client:
                    live, identifiers = [], set()
                    def post(path, payload):
                        response = client.post("/api" + path, json=payload)
                        response.raise_for_status()
                        return response.json()

                    def detail(contract):
                        response = client.get(f"/api/contracts/{contract}")
                        response.raise_for_status()
                        return response.json()["versions"][0]

                    def query(version, expected, correction):
                        result = post(f"/versions/{version}/ask", {"text": "목록 제출 날짜는?"})
                        assert result["refs"] and result["refs"][0].get("correction_id") == correction, result
                        if result["verified_answer"]:
                            assert result["answer"] == expected + "까지", result
                        else:
                            report["query_abstentions"] += 1

                    def erase(contract):
                        with transaction(engine) as conn:
                            removed = purge(conn, contract, str(contract))
                        assert removed["qdrant_collections"] == 1, removed
                        assert client.get(f"/api/contracts/{contract}").status_code == 404
                        report["deleted_contracts"] += 1

                    for cycle in range(1, args.cycles + 1):
                        if perf_counter() - started >= args.max_seconds:
                            report["stop_reason"] = "time_limit"
                            break
                        cycle_started = perf_counter()
                        raw = "가상의 운영자는 2035-01-09까지 목록을 제출한다."
                        initial = raw.replace("2035-01-09", "2035-01-02") if args.replace_previous else raw
                        upload = client.post("/api/contracts", data={"info": json.dumps({"title": f"가상 반복 검증 {cycle}"})},
                                             files={"file": ("synthetic.txt", initial.encode())})
                        upload.raise_for_status()
                        contract, version = upload.json()["id"], upload.json()["version"]
                        identifiers.add(contract)
                        previous_id = None
                        if args.replace_previous:
                            previous = post(f"/versions/{version}/obligations", {"party": "운영자", "action": "이전 목록 제출",
                                "rule": {"kind": "fixed", "date": "2035-01-02"}, "refs": [{"id": 1, "quote": initial}]})
                            previous_id = previous["id"]
                            post(f"/obligations/{previous_id}/review", {
                                "state": "approved", "revision": 1, "note": "합성 이전 버전 원문 대조"})
                            revised = client.post(f"/api/contracts/{contract}/versions", files={"file": ("revision.txt", raw.encode())})
                            revised.raise_for_status()
                            version = revised.json()["version"]
                        # The OCR state is synthetic metadata; this test does not measure Tesseract accuracy.
                        with transaction(engine) as conn:
                            blocks = conn.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
                            blocks = [{**block, "source": "ocr", "engine": "synthetic-soak", "language": "kor"}
                                      for block in blocks]
                            conn.execute(versions.update().where(versions.c.id == version).values(blocks=blocks, state="parsed_ocr"))
                        post(f"/versions/{version}/analyze", {})
                        document = detail(contract)
                        assert document["job"]["state"] == "waiting", document["job"]
                        item, = document["obligations"]
                        corrected = raw.replace("2035-01-09", "2035-01-16")
                        post(f"/versions/{version}/ocr/1/corrections", {"text": corrected, "reason": "합성 반복 검증 첫 보정"})
                        edited = client.put(f"/api/obligations/{item['id']}", json={**item["data"],
                            "revision": item["revision"], "party": "운영자", "assignee": "fiction", "action": "목록 제출",
                            "previous_id": previous_id,
                            "rule": {"kind": "fixed", "date": "2035-01-16"},
                            "refs": [{"id": 1, "quote": corrected, "correction_id": 1}], "reason": "합성 정답에 따른 검토"})
                        edited.raise_for_status()
                        item = post(f"/obligations/{item['id']}/review", {"state": "approved", "revision": edited.json()["revision"],
                            "note": "합성 원문 숫자 대조", "confirm_ocr_numbers": True})
                        post(f"/versions/{version}/finish-review", {})
                        query(version, "2035-01-16", 1)
                        latest = raw.replace("2035-01-09", "2035-01-23")
                        post(f"/versions/{version}/ocr/1/corrections", {"text": latest, "previous_id": 1, "reason": "합성 추가 보정"})
                        current = detail(contract)["obligations"][0]
                        assert current["ocr_updates"], current
                        item = post(f"/obligations/{item['id']}/review", {"state": "approved", "revision": current["revision"],
                            "note": "합성 최근 보정 확인과 기존 일정 보존", "confirm_ocr_numbers": True,
                            "ocr_review_versions": current["ocr_review_versions"]})
                        if args.replace_previous:
                            replacement = {"state": "approved", "revision": item["revision"], "replace_previous": True,
                                           "confirm_ocr_numbers": True, "note": "합성 OCR 확인 유지와 이전 일정 대체"}
                            item = post(f"/obligations/{item['id']}/review", replacement)
                            assert item["history"][-1]["ocr_review_carried_versions"] == {"1": 2}, item
                            assert post(f"/obligations/{item['id']}/review", replacement) == item
                            assert detail(contract)["obligations"][0]["ocr_updates"] == []
                            all_versions = client.get(f"/api/contracts/{contract}").json()["versions"]
                            former = next(row for entry in all_versions for row in entry["obligations"] if row["id"] == previous_id)
                            assert former["state"] == "superseded" and sum(
                                event["action"] == "superseded" for event in former["history"]) == 1, former
                            report["version_replacement_cycles"] += 1
                            last = raw.replace("2035-01-09", "2035-01-30")
                            post(f"/versions/{version}/ocr/1/corrections", {
                                "text": last, "previous_id": 2, "reason": "대체 이후 합성 보정"})
                            replacement_review = {**replacement, "revision": item["revision"],
                                "ocr_review_versions": {"1": 3}, "note": "대체 상태를 유지한 추가 OCR 보정 확인"}
                            item = post(f"/obligations/{item['id']}/review", replacement_review)
                            assert item["history"][-1]["replace_previous_requested"]
                            assert "previous_id" not in item["history"][-1]
                            assert post(f"/obligations/{item['id']}/review", replacement_review) == item
                            report["replacement_review_retry_cycles"] += 1
                            query(version, "2035-01-30", 3)
                        else:
                            query(version, "2035-01-23", 2)
                        expected_date, correction_id = ("2035-01-30", 3) if args.replace_previous else ("2035-01-23", 2)
                        query(version, expected_date, correction_id)
                        proof = f"합성 증빙 {cycle}".encode()
                        complete = client.post(f"/api/obligations/{item['id']}/progress-with-file",
                            data={"info": json.dumps({"state": "done", "revision": item["revision"], "note": "합성 이행 완료"})},
                            files={"file": ("proof.txt", proof)})
                        complete.raise_for_status()
                        attachment = complete.json()["history"][-1]["attachment"]["id"]
                        downloaded = client.get(f"/api/obligations/{item['id']}/evidence/{attachment}")
                        downloaded.raise_for_status()
                        assert downloaded.content == proof
                        live.append(contract)
                        report["peak_live_contracts"] = max(report["peak_live_contracts"], len(live))
                        if len(live) > args.retain_contracts:
                            erase(live.pop(0))
                        report["completed_cycles"] = cycle
                        if cycle == 1 or cycle % 10 == 0:
                            gc.collect()
                            record = {"cycle": cycle, "live_contracts": len(live),
                                      "cycle_seconds": round(perf_counter() - cycle_started, 3), **resources()}
                            records.append(record)
                            save()
                            print(json.dumps(record), flush=True)
                    else:
                        report["stop_reason"] = "cycle_limit"
                    if not records or records[-1]["cycle"] != report["completed_cycles"]:
                        gc.collect()
                        records.append({"cycle": report["completed_cycles"], **resources()})
                    if not report["completed_cycles"]:
                        raise RuntimeError("제한 시간 안에 완료한 반복 검증이 없습니다.")
                    for contract in live:
                        erase(contract)
                    assert client.get("/api/contracts").json() == []
                    with closing(QdrantClient(path=str(folder / "qdrant"))) as index:
                        assert index.get_collections().collections == []
                    with closing(sqlite3.connect(folder / "analysis.sqlite")) as graph:
                        assert graph.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0] == 0
                    report["distinct_contract_ids"] = len(identifiers)
                    assert not args.retain_contracts or len(identifiers) == report["completed_cycles"]
                    assert report["deleted_contracts"] == report["completed_cycles"]
                    report["remaining_contracts_collections_checkpoints"] = 0
            finally:
                engine.dispose()
        report.update(passed=True, temporary_stores_removed=True, resources_after_cleanup=resources())
        report["sampled_peak_rss_mib"] = max(record["rss_mib"] for record in records)
        report["sampled_peak_handles"] = max(record["handles"] for record in records)
    except Exception as error:
        report.update(error=type(error).__name__ + ": " + str(error), resources_at_failure=resources())
        save()
        raise
    save()
    print(json.dumps({key: value for key, value in report.items() if key != "records"}), flush=True)


if __name__ == "__main__":
    main()
