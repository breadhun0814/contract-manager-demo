"""Actual local Qwen/E5 API checks with synthetic natural and attached deadline questions and OCR corrections.

OCR metadata is manufactured here; this does not measure Tesseract recognition.
"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from qdrant_client import QdrantClient
from sqlalchemy import select
import torch

from manage import create_user, purge
from store import configure, transaction, versions
from tests.restore_rehearsal import open_workspace
from tests.runtime_metadata import source_metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cycles", type=int, default=5)
    args = parser.parse_args()
    if args.output.exists() or not 1 <= args.cycles <= 20:
        parser.error("새 출력 경로와 1-20 주기를 지정하세요.")
    for key in ("AI_LOCAL_MODEL", "AI_LOCAL_ADAPTER", "AI_LOCAL_EMBED_MODEL"):
        if not os.environ.get(key):
            parser.error(f"{key} 로컬 경로가 필요합니다.")
    torch.set_num_threads(4)
    os.environ.update(AI_ALLOW_OPENAI="0", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    started = perf_counter()
    report = {"synthetic": True, "actual_qwen_e5": True, "synthetic_ocr_metadata": True,
              "cycles": args.cycles, "completed_cycles": 0, "queries": 0, "verified_citations": 0,
              "guarded_abstentions": 0, "unauthorized_queries": 0, "stale_corrections": 0,
              "passed": False, **source_metadata(__file__)}
    scratch = Path("runs/date-form-workspaces").resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="synthetic-", dir=scratch) as directory:
        folder = Path(directory)
        engine = configure("sqlite:///" + (folder / "database.sqlite").as_posix())
        try:
            with open_workspace(folder, os.environ["AI_LOCAL_MODEL"], initialize=True) as client:
                with transaction(engine) as connection:
                    create_user(connection, "outside", "fiction-amount-password", "reviewer")
                login = client.post("/api/login", json={"name": "outside", "password": "fiction-amount-password"})
                login.raise_for_status()
                outside = {"Authorization": "Bearer " + login.json()["token"]}
                question = {"text": "구매자의 보고서는 언제인가요?"}

                def query(version, correction, expected):
                    for text in ("구매자의 보고서는 언제인가요?", "구매자의 보고서제출기한은?", "구매자의 보고서를 제출하는 날은?",
                                 "구매자의 보고서를 언제 제출해야해요?", "구매자의 보고서제출해야할기한은?",
                                 "구매자의 보고서 기한은 뭔가요?"):
                        response = client.post(f"/api/versions/{version}/ask", json={"text": text})
                        response.raise_for_status()
                        result = response.json()
                        assert result["verified_answer"] is bool(expected), result
                        assert result["refs"][0].get("correction_id", 0) == correction, result
                        if expected:
                            assert result["answer"] == expected, result
                            assert expected in result["refs"][0]["text"], result
                            report["verified_citations"] += 1
                        else:
                            report["guarded_abstentions"] += 1
                        report["queries"] += 1

                for cycle in range(args.cycles):
                    day = f"2298-05-{11 + cycle:02d}"
                    revised = f"2298-06-{12 + cycle:02d}"
                    raw = f"구매자는 {day}까지 보고서를 제출한다."
                    upload = client.post("/api/contracts", data={"info": json.dumps({"title": "합성 금액 근거 대조"})},
                                         files={"file": ("fiction.txt", raw.encode())})
                    upload.raise_for_status()
                    contract, version = upload.json()["id"], upload.json()["version"]
                    with transaction(engine) as connection:
                        blocks = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
                        blocks[0].update(source="ocr", engine="synthetic", page=1, box=None, language="kor")
                        connection.execute(versions.update().where(versions.c.id == version).values(blocks=blocks, state="parsed_ocr"))
                    query(version, 0, day + "까지")
                    path = f"/api/versions/{version}/ocr/1/corrections"
                    updated = f"구매자는 {revised}까지 보고서를 제출한다."
                    amendments = [
                        (f"공급자는 {day}까지 보고서를 제출한다.", ""),
                        (updated, revised + "까지"),
                        (f"구매자는 {day}까지 보고서를 제출할 수 있다.", ""),
                        (f"구매자는 검사가 완료된 경우 {day}까지 보고서를 제출한다.", ""),
                        (raw + "\n" + updated, ""),
                    ]
                    for correction, (text, expected) in enumerate(amendments, 1):
                        response = client.post(path, json={"text": text, "previous_id": correction - 1 or None,
                                                           "reason": "합성 금액 근거 대조"})
                        response.raise_for_status()
                        query(version, correction, expected)
                    stale = client.post(path, json={"text": raw, "previous_id": 1, "reason": "합성 오래된 보정"})
                    assert stale.status_code == 409, stale.text
                    report["stale_corrections"] += 1
                    query(version, 5, "")
                    new = client.post(f"/api/contracts/{contract}/versions", files={"file": ("new.txt", (raw + "\n합성 새 버전.").encode())})
                    new.raise_for_status()
                    query(new.json()["version"], 0, day + "까지")
                    query(version, 5, "")
                    denied = client.post(f"/api/versions/{version}/ask", headers=outside, json=question)
                    assert denied.status_code == 404, denied.text
                    report["unauthorized_queries"] += 1
                    with transaction(engine) as connection:
                        original = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
                        assert original[0]["text"] == raw
                        removed = purge(connection, contract, str(contract))
                        assert removed["qdrant_collections"] == 2, removed
                    report["completed_cycles"] += 1
                assert client.get("/api/contracts").json() == []
                with closing(QdrantClient(path=str(folder / "qdrant"))) as index:
                    assert index.get_collections().collections == []
                report["remaining_contracts_collections"] = 0
        finally:
            engine.dispose()
    report.update(passed=True, temporary_stores_removed=not folder.exists(), elapsed_seconds=round(perf_counter() - started, 3))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
