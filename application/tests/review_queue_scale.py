"""Exercise scoped review of many obligations using an isolated synthetic database."""
import argparse
import json
import statistics
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from api import Draft, add_version, create_app, plan
from documents import parse
from manage import create_user
from sqlalchemy import select
from store import configure, contracts, metadata, now, obligations, transaction, versions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    documents, obligations_per_document, requests = 40, 12, 5
    payment = "제1조 (지급) 구매자는 2032-02-29까지 정산서를 제출한다."
    exception = "제2조 (제외) 제1조에도 불구하고 면제 대상은 지급 절차에서 제외한다."
    implicit = "제3조 (정산 보류) 구매자는 검수 미완료 시 정산서 제출을 보류한다."
    raw = "\n".join((payment, exception, implicit) + ("기타 업무 절차는 별도의 서면 통지로 확인한다.",) * 150).encode()
    blocks, state = parse("synthetic.txt", raw)
    expected = documents * obligations_per_document
    with TemporaryDirectory() as directory:
        database = (Path(directory) / "synthetic.sqlite").as_posix()
        engine = configure(f"sqlite:///{database}")
        try:
            metadata.create_all(engine)
            with transaction(engine) as connection:
                reviewer = create_user(connection, "synthetic-reviewer", "synthetic-password", "reviewer")
                create_user(connection, "unassigned-reviewer", "synthetic-password", "reviewer")
                for index in range(documents):
                    contract = connection.execute(contracts.insert().values(
                        owner=reviewer, created=now(),
                        info={"title": f"가상 검토 {index}", "counterparty": "가상 상대방"},
                    )).inserted_primary_key[0]
                    version = add_version(connection, contract, "synthetic.txt", raw, blocks, state)
                    connection.execute(obligations.insert(), [
                        {"version_id": version, "state": "candidate", "progress": "todo", "revision": 1,
                         "data": Draft(action=f"가상 검토 의무 {number}",
                                       refs=[{"id": 1, "quote": payment}]).model_dump(mode="json"),
                         "schedule": {}, "history": []}
                        for number in range(obligations_per_document)
                    ])
            with TestClient(create_app(engine)) as client:
                def sign_in(name):
                    response = client.post("/api/login", json={"name": name, "password": "synthetic-password"})
                    response.raise_for_status()
                    return {"Authorization": "Bearer " + response.json()["token"]}

                denied = client.get("/api/review-queue", headers=sign_in("unassigned-reviewer"))
                denied.raise_for_status()
                assert denied.json() == []
                headers = sign_in("synthetic-reviewer")
                durations = []
                for _ in range(requests):
                    started = time.perf_counter()
                    response = client.get("/api/review-queue", headers=headers)
                    response.raise_for_status()
                    items = response.json()
                    durations.append(time.perf_counter() - started)
                    assert len(items) == expected
                    assert all(item["review_types"] == ["qualifier", "deadline"] for item in items)
                    assert all("명시적 참조 없는 조건·예외 후보 1건" in item["reasons"] for item in items)
                # Mix ordinary candidates with approved OCR evidence awaiting a later correction review.
                with transaction(engine) as connection:
                    corrected = payment.replace("2032-02-29", "2032-03-08")
                    revised = [{**block, "source": "ocr", "engine": "synthetic-scale", "language": "kor",
                                "corrections": [{"id": 1, "text": corrected}]} if block["id"] == 1 else block
                               for block in blocks]
                    connection.execute(versions.update().values(blocks=revised, state="parsed_ocr"))
                    for version_id in connection.scalars(select(versions.c.id)):
                        rows = connection.execute(select(obligations).where(
                            obligations.c.version_id == version_id).order_by(obligations.c.id)).mappings().all()
                        for row in rows[:obligations_per_document // 2]:
                            data = {**row["data"], "party": "구매자", "assignee": "synthetic-reviewer",
                                    "rule": {"kind": "fixed", "date": "2032-02-29"}}
                            connection.execute(obligations.update().where(obligations.c.id == row["id"]).values(
                                state="approved", data=data, schedule=plan(data),
                                history=[{"action": "approved", "by": "synthetic-reviewer", "note": "합성 원본 대조"}]))
                denied_headers = sign_in("unassigned-reviewer")
                assert client.get("/api/contracts", headers=denied_headers).json() == []
                assert client.get("/api/review-queue", headers=denied_headers).json() == []
                list_durations = []
                for _ in range(requests):
                    started = time.perf_counter()
                    response = client.get("/api/contracts", headers=headers)
                    response.raise_for_status()
                    summaries = response.json()
                    list_durations.append(time.perf_counter() - started)
                    assert len(summaries) == documents
                    assert all(row["pending"] == obligations_per_document for row in summaries)
                    assert all(row["ocr_pending"] == obligations_per_document // 2 for row in summaries)
                mixed = client.get("/api/review-queue", headers=headers)
                mixed.raise_for_status()
                assert len(mixed.json()) == expected
                assert sum(row["state"] == "approved" and row["review_types"] == ["ocr"]
                           for row in mixed.json()) == expected // 2
            report = {"synthetic": True, "documents": documents, "obligations": expected, "requests_per_phase": requests,
                      "candidate_queue_median_seconds": round(statistics.median(durations), 6),
                      "mixed_contract_list_median_seconds": round(statistics.median(list_durations), 6),
                      "mixed_ocr_pending": expected // 2, "unassigned_results": 0, "passed": True}
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"PASS: {documents} documents, {expected} review entries, {requests} requests. "
                  f"Explicit and implicit candidates present. Median {statistics.median(durations):.3f}s.")
            print(json.dumps(report, ensure_ascii=False))
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
