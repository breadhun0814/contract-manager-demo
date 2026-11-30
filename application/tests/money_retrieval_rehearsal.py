"""Actual local Qwen/E5 API checks with synthetic 400-block retrieval omissions and OCR corrections.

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
              "source_blocks_per_version": 400, "negative_correction_ref_optional_when_outside_retrieval": True,
              "cycles": args.cycles, "completed_cycles": 0, "queries": 0, "verified_citations": 0,
              "guarded_abstentions": 0, "unauthorized_queries": 0, "stale_corrections": 0,
              "passed": False, **source_metadata(__file__)}
    scratch = Path("runs/money-retrieval-workspaces").resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="synthetic-", dir=scratch) as directory:
        folder = Path(directory)
        engine = configure("sqlite:///" + (folder / "database.sqlite").as_posix())
        try:
            with open_workspace(folder, os.environ["AI_LOCAL_MODEL"], initialize=True) as client:
                with transaction(engine) as connection:
                    create_user(connection, "outside", "fiction-money-owner-password", "reviewer")
                login = client.post("/api/login", json={"name": "outside", "password": "fiction-money-owner-password"})
                login.raise_for_status()
                outside = {"Authorization": "Bearer " + login.json()["token"]}
                target_id = 398
                question = {"text": "구매자의 보증금 금액은 얼마인가요?"}

                def query(version, correction, expected):
                    response = client.post(f"/api/versions/{version}/ask", json=question)
                    response.raise_for_status()
                    result = response.json()
                    assert result["verified_answer"] is bool(expected), result
                    target = next((ref for ref in result["refs"] if ref["id"] == target_id), None)
                    if expected or target:
                        assert target and target.get("correction_id", 0) == correction, result
                    if expected:
                        assert result["answer"] == expected, result
                        assert expected in result["refs"][0]["text"], result
                        report["verified_citations"] += 1
                    else:
                        report["guarded_abstentions"] += 1
                    report["queries"] += 1

                for cycle in range(args.cycles):
                    amount = f"{350000 + cycle * 10000:,}"
                    revised = f"{470000 + cycle * 10000:,}"
                    owned = f"구매자의 보증금은 {amount}원이다."
                    notes = [f"구매자의 보증금 금액은 문서 구분 항목이며 분류 번호는 R{n:04d}이다." for n in range(397)]
                    raw = "\n".join([*notes, owned, f"공급자의 보증금은 {revised}원이다.", "다만 폐업한 경우 공급자의 보증금은 면제된다."])
                    upload = client.post("/api/contracts", data={"info": json.dumps({"title": "합성 400문단 금액 원문 보완"})},
                                         files={"file": ("fiction.txt", raw.encode())})
                    upload.raise_for_status()
                    contract, version = upload.json()["id"], upload.json()["version"]
                    with transaction(engine) as connection:
                        blocks = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
                        blocks[target_id - 1].update(source="ocr", engine="synthetic", page=1, box=None, language="kor")
                        connection.execute(versions.update().where(versions.c.id == version).values(blocks=blocks, state="parsed_ocr"))
                    query(version, 0, owned)
                    path = f"/api/versions/{version}/ocr/{target_id}/corrections"
                    updated = f"구매자의 보증금은 +{revised}원이다."
                    amendments = [
                        (owned.replace("구매자", "위탁자"), ""),
                        (updated, updated),
                        (f"구매자의 보증금 검토 문서의 계좌 잔액은 {amount}원이다.", ""),
                        (f"구매자의 보증금은 별도로 정하며 수리비는 {amount}원이다.", ""),
                        (owned + f"\n구매자의 보증금은 {revised}원이다.", ""),
                    ]
                    for correction, (text, expected) in enumerate(amendments, 1):
                        response = client.post(path, json={"text": text, "previous_id": correction - 1 or None,
                                                           "reason": "합성 400문단 금액 원문 보완"})
                        response.raise_for_status()
                        query(version, correction, expected)
                    stale = client.post(path, json={"text": owned, "previous_id": 1, "reason": "합성 오래된 보정"})
                    assert stale.status_code == 409, stale.text
                    report["stale_corrections"] += 1
                    query(version, 5, "")
                    new = client.post(f"/api/contracts/{contract}/versions", files={"file": ("new.txt", (raw + " 합성 새 버전.").encode())})
                    new.raise_for_status()
                    query(new.json()["version"], 0, owned)
                    query(version, 5, "")
                    denied = client.post(f"/api/versions/{version}/ask", headers=outside, json=question)
                    assert denied.status_code == 404, denied.text
                    report["unauthorized_queries"] += 1
                    with transaction(engine) as connection:
                        original = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
                        assert [block["text"] for block in original] == raw.splitlines()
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
