"""Repeat actual local-model query eligibility as synthetic OCR corrections change meaning."""
import argparse
from contextlib import closing
from datetime import date, timedelta
import gc
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import psutil
from qdrant_client import QdrantClient
from sqlalchemy import select
import torch

from manage import create_user, purge
from store import configure, transaction, versions
from tests.restore_rehearsal import open_workspace
from tests.runtime_metadata import source_metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--embed-model", type=Path, required=True)
    parser.add_argument("--cycles", type=int, default=20)
    parser.add_argument("--max-seconds", type=int, default=600)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--action-forms", action="store_true", help="Exercise polite questions and attached negative predicates.")
    args = parser.parse_args()
    if not 1 <= args.cycles <= 1000 or not 1 <= args.max_seconds <= 7200 or args.output.exists():
        parser.error("새 출력 경로와 --cycles 1-1000, --max-seconds 1-7200을 지정하세요.")
    torch.set_num_threads(4)
    os.environ.update(AI_LOCAL_MODEL=str(args.model.resolve()), AI_LOCAL_ADAPTER=str(args.adapter.resolve()),
                      AI_LOCAL_EMBED_MODEL=str(args.embed_model.resolve()), AI_LOCAL_DEVICE="cpu",
                      AI_EXTRACTION_MODE="spans", AI_ALLOW_OPENAI="0", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    started = perf_counter()
    process = psutil.Process()
    def resources():
        return {"rss_mib": round(process.memory_info().rss / 2**20, 2),
                "handles": process.num_handles() if os.name == "nt" else process.num_fds()}
    report = {"synthetic": True, "actual_qwen_e5": True, "synthetic_ocr_metadata": True,
              "purpose": "Query/cache lifecycle, not Tesseract accuracy or independent contract accuracy.",
              "action_surface_forms": args.action_forms,
              "requested_cycles": args.cycles, "max_seconds": args.max_seconds,
              "completed_cycles": 0, "queries": 0, "verified_citations": 0, "guarded_abstentions": 0,
              "saved_corrections": 0, "stale_correction_rejections": 0, "unauthorized_queries": 0,
              "duplicate_version_reuses": 0,
              "deleted_contracts": 0, "records": [], "passed": False,
              **source_metadata(__file__)}
    def save():
        report["elapsed_seconds"] = round(perf_counter() - started, 3)
        temporary = args.output.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
    scratch = Path("runs/scope-review-workspaces").resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        with TemporaryDirectory(prefix="synthetic-", dir=scratch) as directory:
            folder = Path(directory).resolve()
            assert folder.is_relative_to(scratch)
            engine = configure("sqlite:///" + (folder / "database.sqlite").as_posix())
            try:
                with open_workspace(folder, str(args.model.resolve()), initialize=True) as client:
                    with transaction(engine) as connection:
                        create_user(connection, "outsider", "synthetic-query-role-password", "reviewer")
                    outsider = client.post("/api/login", json={"name": "outsider", "password": "synthetic-query-role-password"})
                    outsider.raise_for_status()
                    outside_headers = {"Authorization": "Bearer " + outsider.json()["token"]}
                    ids = set()
                    question = {"text": "매수인의 교정 기록표 제출 기한은?"}
                    if args.action_forms:
                        question["text"] = "매수인은 교정 기록표를 언제까지 제출해야하나요?"
                    def post(path, data):
                        result = client.post(path, json=data)
                        result.raise_for_status()
                        return result.json()
                    def query(version, verified, correction, date=None):
                        result = post(f"/api/versions/{version}/ask", question)
                        assert result["verified_answer"] is verified, result
                        assert result["refs"] and result["refs"][0].get("correction_id", 0) == correction, result
                        if verified:
                            assert result["answer"] == date + "까지", result
                            assert date in result["refs"][0]["text"], result
                            report["verified_citations"] += 1
                        else:
                            report["guarded_abstentions"] += 1
                        report["queries"] += 1
                    for cycle in range(1, args.cycles + 1):
                        if perf_counter() - started >= args.max_seconds:
                            report["stop_reason"] = "time_limit"
                            break
                        first_date = (date(2096, 1, 1) + timedelta(days=cycle * 2)).isoformat()
                        second_date = (date.fromisoformat(first_date) + timedelta(days=1)).isoformat()
                        raw = (f"매수인은 {first_date}까지 교정 기록표를 제출한다. "
                               "다만 정전인 경우 공급자는 예비 부품을 반환한다.")
                        if args.action_forms:
                            raw = raw.replace("제출한다", "제출합니다").replace("반환한다", "반환합니다")
                        response = client.post("/api/contracts", data={"info": json.dumps({"title": f"가상 의미 보정 {cycle}"})},
                                               files={"file": ("fiction.txt", raw.encode())})
                        response.raise_for_status()
                        contract, version = response.json()["id"], response.json()["version"]
                        ids.add(contract)
                        # This metadata is generated by the harness, not by Tesseract.
                        with transaction(engine) as connection:
                            blocks = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
                            blocks[0].update(source="ocr", engine="synthetic", language="kor", page=1, box=None)
                            connection.execute(versions.update().where(versions.c.id == version).values(blocks=blocks, state="parsed_ocr"))
                        query(version, True, 0, first_date)
                        path = f"/api/versions/{version}/ocr/1/corrections"
                        denial = (" 매수인은 교정 기록표를 제출하지아니한다." if args.action_forms
                                  else " 매수인은 교정 기록표 제출 의무가 없다.")
                        post(path, {"text": raw + denial, "reason": "합성 부정 대조"})
                        report["saved_corrections"] += 1
                        query(version, False, 1)
                        revised = raw.replace(first_date, second_date)
                        post(path, {"text": revised, "previous_id": 1, "reason": "합성 독립 의무 대조"})
                        report["saved_corrections"] += 1
                        query(version, True, 2, second_date)
                        omitted = " 다만 정전인 경우 제출하지아니한다." if args.action_forms else " 다만 정전인 경우 제출하지 않는다."
                        post(path, {"text": revised + omitted,
                                    "previous_id": 2, "reason": "합성 대상 생략 예외"})
                        report["saved_corrections"] += 1
                        query(version, False, 3)
                        post(path, {"text": revised + " 다만 이를 갈음하는 경우 공급자는 예비 부품을 반환한다.",
                                    "previous_id": 3, "reason": "합성 지시 대상 미확정 대조"})
                        report["saved_corrections"] += 1
                        query(version, False, 4)
                        stale = client.post(path, json={"text": raw, "previous_id": 1, "reason": "합성 오래된 요청"})
                        assert stale.status_code == 409, stale.text
                        report["stale_correction_rejections"] += 1
                        query(version, False, 4)
                        duplicate = client.post(f"/api/contracts/{contract}/versions", files={"file": ("duplicate.txt", raw.encode())})
                        duplicate.raise_for_status()
                        assert duplicate.json()["version"] == version
                        report["duplicate_version_reuses"] += 1
                        next_version = client.post(f"/api/contracts/{contract}/versions",
                                                   files={"file": ("next.txt", (raw + "\n합성 새 버전 표시.").encode())})
                        next_version.raise_for_status()
                        assert next_version.json()["version"] != version
                        query(next_version.json()["version"], True, 0, first_date)
                        query(version, False, 4)
                        denied = client.post(f"/api/versions/{version}/ask", headers=outside_headers, json=question)
                        assert denied.status_code == 404, denied.text
                        report["unauthorized_queries"] += 1
                        with transaction(engine) as connection:
                            removed = purge(connection, contract, str(contract))
                        assert removed["qdrant_collections"] == 2, removed
                        assert client.get(f"/api/contracts/{contract}").status_code == 404
                        report["deleted_contracts"] += 1
                        report["completed_cycles"] = cycle
                        if cycle == 1 or cycle % 10 == 0:
                            gc.collect()
                            record = {"cycle": cycle, **resources()}
                            report["records"].append(record)
                            save()
                            print(json.dumps(record), flush=True)
                    else:
                        report["stop_reason"] = "cycle_limit"
                    assert report["completed_cycles"] > 0
                    assert report["completed_cycles"] == report["deleted_contracts"]
                    assert client.get("/api/contracts").json() == []
                    with closing(QdrantClient(path=str(folder / "qdrant"))) as index:
                        assert index.get_collections().collections == []
                    report.update(distinct_contract_ids=len(ids),
                                  identifier_reuse_cycles=report["completed_cycles"] - len(ids),
                                  dates_changed_each_cycle=True, remaining_contracts_collections=0)
            finally:
                engine.dispose()
        report.update(passed=True, temporary_stores_removed=not folder.exists(), resources_after_cleanup=resources())
    except Exception as error:
        report.update(error=type(error).__name__ + ": " + str(error))
        save()
        raise
    save()
    print(json.dumps({key: value for key, value in report.items() if key != "records"}), flush=True)


if __name__ == "__main__":
    main()
