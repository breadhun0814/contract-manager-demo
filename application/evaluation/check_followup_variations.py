"""Exercise local citation and review semantics on fictional generated variations."""
import argparse
import json
import os
from pathlib import Path
import sys

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from documents import parse
from evidence import choose_evidence
from ml import retrieval_context
from modeling import LocalModel


OBJECTS = (
    ("골판", "흡음판", "시험표"), ("분기", "합산", "측정표"),
    ("화물", "승객", "운행표"), ("가압", "감압", "점검표"),
    ("기초", "추가", "내역서"), ("냉수", "온수", "분배표"),
    ("유선", "무선", "설비표"), ("후면", "전면", "확인서"),
    ("진공", "압축", "검사표"), ("초도", "보완", "지급표"),
    ("인수", "폐기", "확정서"), ("단면", "양면", "출력표"),
)


def scenarios():
    for index, (wanted, other, noun) in enumerate(OBJECTS, 1):
        date = f"2096-{index:02d}-17"
        alternative = f"2096-{index:02d}-23"
        query = f"동해 환경팀의 {wanted} {noun} 송부 기한은?"
        duty = f"제11조 (물품) 동해 환경팀은 {date}까지 {wanted}{noun}를 발송한다."
        variants = (
            ("actor_companion", f"서해 환경팀은 {alternative}까지 {wanted}{noun}를 발송한다.", date, [1], []),
            ("object_companion", f"동해 환경팀은 {alternative}까지 {other}{noun}를 발송한다.", date, [1], []),
            ("related_exception", f"다만 승인이 지연된 경우 {wanted} {noun}를 발송하지 않는다.", "", [], [1, 2]),
            ("unrelated_exception", f"다만 승인이 지연된 경우 {other} {noun}를 보관하지 않는다.", date, [1], []),
            ("reference_exception", "제20조 (예외) 제11조에도 불구하고 취소된 계약은 적용에서 제외한다.", "", [], [1, 2]),
            ("two_due_dates", f"동해 환경팀은 {alternative}까지 {wanted} {noun}를 발송한다.", "", [], [1, 2]),
            ("equivalent_date_formats", f"동해 환경팀은 2096년 {index}월 17일 까지 {wanted} {noun}를 발송한다.", date, [1], []),
        )
        for kind, sibling, expected, accepted, review in variants:
            blocks, _ = parse("fiction.txt", (duty + "\n" + sibling).encode())
            yield kind, index, query, blocks, expected + "까지" if expected else "", accepted, review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(2)
    model = LocalModel(os.environ["AI_LOCAL_MODEL"], os.environ["AI_LOCAL_ADAPTER"],
                       device="cpu", embedding_path=os.environ["AI_LOCAL_EMBED_MODEL"])
    rows = []
    for kind, index, question, blocks, expected_quote, accepted, wanted_review in scenarios():
        hits = retrieval_context(blocks, question, model)
        if kind in ("two_due_dates", "equivalent_date_formats"):
            hits = [hit for hit in hits if hit["id"] == 1]
        quote, refs = choose_evidence(model, question, hits, source_blocks=blocks)
        ids = [ref["id"] for ref in refs]
        expected_ids = accepted if expected_quote else wanted_review
        rows.append({"kind": kind, "variation": index, "expected_quote": expected_quote,
                     "expected_paragraphs": expected_ids, "quote": quote, "paragraphs": ids,
                     "correct": quote == expected_quote and ids == expected_ids})
        if len(rows) % 12 == 0:
            print(f"{len(rows)} variations checked", flush=True)
    report = {"synthetic_template_variations": True, "device": "cpu",
              "count": len(rows), "correct": sum(row["correct"] for row in rows), "rows": rows}
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print({key: value for key, value in report.items() if key != "rows"}, flush=True)
    return 0 if report["correct"] == report["count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
