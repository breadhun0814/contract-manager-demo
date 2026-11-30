"""Measure review-candidate links on a separately frozen synthetic dataset."""
import argparse
import hashlib
import json
from pathlib import Path

from clause_links import ClauseLinks


def evaluate(dataset):
    if dataset.get("synthetic") is not True or dataset.get("role") != "evaluation-only":
        raise ValueError("합성 평가 전용 자료인지 확인하세요.")
    reports, names = [], set()
    counts = {"true_positive": 0, "false_positive": 0, "false_negative": 0}
    for case in dataset["cases"]:
        name, texts = case["name"], case["texts"]
        if name in names or not texts or not all(isinstance(text, str) and text.strip() for text in texts):
            raise ValueError("사례 이름과 본문을 확인하세요.")
        names.add(name)
        blocks = [{"id": index, "text": text, "page": None, "box": None}
                  for index, text in enumerate(texts, 1)]
        for identifier, layout in case.get("layout", {}).items():
            blocks[int(identifier) - 1].update(layout)
        identifiers = {block["id"] for block in blocks}
        references, expected = set(case["reference_ids"]), set(case["expected_ids"])
        if (not references or any(type(item) is not int for item in references | expected)
                or not (references | expected) <= identifiers or references & expected):
            raise ValueError("평가 근거와 정답 문단 번호를 확인하세요.")
        found = ClauseLinks(blocks).candidates([{"id": identifier} for identifier in sorted(references)])
        actual = {item["id"] for item in found}
        counts["true_positive"] += len(actual & expected)
        counts["false_positive"] += len(actual - expected)
        counts["false_negative"] += len(expected - actual)
        reports.append({"case": name, "expected_ids": sorted(expected), "found_ids": sorted(actual),
                        "exact": actual == expected, "candidate_reasons": found,
                        "source_sha256": hashlib.sha256("\n".join(texts).encode()).hexdigest()})
    if not reports:
        raise ValueError("평가 사례가 없습니다.")
    tp, fp, fn = (counts[key] for key in ("true_positive", "false_positive", "false_negative"))
    return {"synthetic": True, "role": "evaluation-only", "n": len(reports),
            "exact_cases": sum(report["exact"] for report in reports), **counts,
            "link_precision": tp / (tp + fp) if tp + fp else None,
            "link_recall": tp / (tp + fn) if tp + fn else None,
            "link_f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
            "cases": reports}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw = args.data.read_bytes()
    report = evaluate(json.loads(raw))
    report.update(dataset=str(args.data), dataset_sha256=hashlib.sha256(raw).hexdigest(),
                  clause_links_sha256=hashlib.sha256(Path(__file__).with_name("clause_links.py").read_bytes()).hexdigest())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "cases"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
