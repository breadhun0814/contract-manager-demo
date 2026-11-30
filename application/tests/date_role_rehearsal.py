"""Actual local Qwen/E5 API rehearsal with synthetic document-date/company OCR corrections.

OCR metadata is manufactured here; this does not test Tesseract recognition.
"""
import argparse
from contextlib import closing
from datetime import date, timedelta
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
    parser.add_argument("--compound-questions", action="store_true")
    parser.add_argument("--object-spacing", action="store_true")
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
              "compound_questions": args.compound_questions or args.object_spacing,
              "object_spacing": args.object_spacing,
              "cycles": args.cycles, "completed_cycles": 0, "queries": 0, "verified_citations": 0,
              "guarded_abstentions": 0, "unauthorized_queries": 0, "stale_corrections": 0,
              "passed": False, **source_metadata(__file__)}
    scratch = Path("runs/date-role-workspaces").resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="synthetic-", dir=scratch) as directory:
        folder = Path(directory)
        engine = configure("sqlite:///" + (folder / "database.sqlite").as_posix())
        try:
            with open_workspace(folder, os.environ["AI_LOCAL_MODEL"], initialize=True) as client:
                with transaction(engine) as connection:
                    create_user(connection, "outside", "fiction-date-role-password", "reviewer")
                login = client.post("/api/login", json={"name": "outside", "password": "fiction-date-role-password"})
                login.raise_for_status()
                outside = {"Authorization": "Bearer " + login.json()["token"]}
                question = {"text": ("주식회사 가람기술의 성분 일람표 제출일은?" if args.compound_questions
                                     else "주식회사 가람기술의 성분 일람표 제출 기한은?")}
                if args.object_spacing:
                    question = {"text": "주식회사 가람기술의 해외영업검사기록 제출일은?"}
                def query(version, correction, expected):
                    response = client.post(f"/api/versions/{version}/ask", json=question)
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
                    first = (date(2127, 1, 2) + timedelta(days=cycle * 3)).isoformat()
                    last = (date(2127, 5, 12) + timedelta(days=cycle * 3)).isoformat()
                    revised = (date(2127, 8, 22) + timedelta(days=cycle * 3)).isoformat()
                    raw = f"주식회사 가람기술은 {first}에 작성한 성분 일람표를 {last}까지 제출한다."
                    if args.object_spacing:
                        raw = f"주식회사 가람기술은 {last}까지 해외 영업 검사 기록을 제출한다."
                    upload = client.post("/api/contracts", data={"info": json.dumps({"title": "합성 날짜 역할·회사 주체"})},
                                         files={"file": ("fiction.txt", raw.encode())})
                    upload.raise_for_status()
                    contract, version = upload.json()["id"], upload.json()["version"]
                    with transaction(engine) as connection:
                        blocks = connection.execute(select(versions.c.blocks).where(versions.c.id == version)).scalar_one()
                        blocks[0].update(source="ocr", engine="synthetic", page=1, box=None, language="kor")
                        connection.execute(versions.update().where(versions.c.id == version).values(blocks=blocks, state="parsed_ocr"))
                    query(version, 0, last + "까지")
                    path = f"/api/versions/{version}/ocr/1/corrections"
                    amendments = [
                        (raw.replace(f" {last}까지", ""), ""),
                        (raw.replace(last, revised), revised + "까지"),
                        (raw.replace("가람기술", "나래기술"), ""),
                        (raw + " 다만 폐쇄된 경우 성분 일람표를 제출하지 않는다.", ""),
                        (raw + f"\n주식회사 가람기술은 {revised}까지 성분 일람표를 제출한다.", ""),
                    ]
                    if args.object_spacing:
                        amendments = [
                            (raw.replace("해외", "국내"), ""),
                            (raw.replace("해외 영업 검사 기록", "해외영업 검사기록").replace(last, revised), revised + "까지"),
                            (raw + "\n주식회사 가람기술은 해외영업검사기록을 제출하지 않는다.", ""),
                            (raw + "\n주식회사 가람기술은 국내영업검사기록을 제출하지 않는다.", last + "까지"),
                            (raw + f"\n주식회사 가람기술은 {revised}까지 해외영업검사기록을 제출한다.", ""),
                        ]
                    for correction, (text, expected) in enumerate(amendments, 1):
                        response = client.post(path, json={"text": text, "previous_id": correction - 1 or None,
                                                           "reason": "합성 날짜 역할·회사 주체 대조"})
                        response.raise_for_status()
                        query(version, correction, expected)
                    stale = client.post(path, json={"text": raw, "previous_id": 1, "reason": "합성 오래된 보정"})
                    assert stale.status_code == 409, stale.text
                    report["stale_corrections"] += 1
                    query(version, 5, "")
                    new = client.post(f"/api/contracts/{contract}/versions", files={"file": ("new.txt", (raw + "\n합성 새 버전.").encode())})
                    new.raise_for_status()
                    query(new.json()["version"], 0, last + "까지")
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
