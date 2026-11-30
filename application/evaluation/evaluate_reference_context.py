"""Run new synthetic reference cases against a chosen source checkout and real local models."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def cases():
    source = "제6조 (검사) 구매자는 2091-08-07까지 정밀 점검표를 제출한다."
    yield "plain", [source], "2091-08-07까지", []
    for reference in ("위 의무", "이 기한", "해당 제출 의무", "상기 의무"):
        yield reference, [source, f"다만 정전이 발생한 경우 {reference}를 적용하지 않는다."], "", [1, 2]
    yield "other_action", [source, "다만 정전이 발생한 경우 위 보관 의무를 면제한다."], "2091-08-07까지", []
    yield "other_target", [source, "다만 정전이 발생한 경우 예비 장비를 반납하지 않는다."], "2091-08-07까지", []
    yield "other_article", [source, "제7조 (보관) 다만 정전이 발생한 경우 위 의무를 면제한다."], "2091-08-07까지", []
    yield "duplicate_titles", [source + " 「제출 정지」에 따른다.",
                               "제7조 (제출 정지) 정전인 경우 정밀 점검표를 제출하지 않는다.",
                               "제8조 (제출 정지) 폐업인 경우 정밀 점검표를 제출하지 않는다."], "", [1, 2, 3]
    yield "beyond_ui_limit", [source, *(f"제{n + 10}조 구매자는 정전인 경우 간이 점검표를 제출하지 않는다." for n in range(12)),
                              "제40조 구매자는 정전인 경우 정밀 점검표를 제출하지 않는다."], "", [1, 14]
    yield "preceding_other_duty", ["구매자는 예비 장비를 보관한다.",
                                    "다만 정전이 발생한 경우 위 의무를 면제한다.",
                                    "구매자는 2091-08-07까지 정밀 점검표를 제출한다."], "2091-08-07까지", []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = args.source_root.resolve()
    sys.path.insert(0, str(root))
    import torch
    from documents import parse
    from evidence import choose_evidence, guarded_evidence
    from ml import retrieval_context
    from modeling import LocalModel
    torch.set_num_threads(4)
    model = LocalModel(os.environ["AI_LOCAL_MODEL"], os.environ["AI_LOCAL_ADAPTER"], device="cpu",
                       embedding_path=os.environ["AI_LOCAL_EMBED_MODEL"])
    rows = []
    question = "구매자의 정밀 점검표 제출 기한은?"
    for name, paragraphs, expected_quote, expected_review in cases():
        blocks, _ = parse("fiction.txt", "\n".join(paragraphs).encode())
        hits = retrieval_context(blocks, question, model)
        eligible, review = guarded_evidence(question, hits, source_blocks=blocks)
        quote, refs = choose_evidence(model, question, hits, source_blocks=blocks)
        actual_review = [ref["id"] for ref in refs] if not quote else []
        expected_eligibility = bool(expected_quote)
        rows.append({"case": name, "question": question, "source": paragraphs,
                     "retrieved_ids": [block["id"] for block in hits],
                     "expected_quote": expected_quote, "expected_review": expected_review,
                     "eligible_quotes": [offer["quote"] for offer in eligible],
                     "review_before_model": [block["id"] for block in review],
                     "rule_correct": bool(eligible) == expected_eligibility,
                     "quote": quote, "ref_ids": [ref["id"] for ref in refs],
                     "correct": quote == expected_quote and actual_review == expected_review})
    report = {"synthetic": True, "purpose": "New development cases; not independent enterprise accuracy.",
              "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
              "source_dirty": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=root)),
              "runtime_files_sha256": {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                                       for name in ("evidence.py", "clause_links.py", "ai_routes.py", "modeling.py", "ml.py")},
              "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "model": "Qwen2.5-0.5B-Instruct", "adapter": "qwen-ko-v3", "embedding": "multilingual-e5-small",
              "device": "cpu", "threads": 4, "cases": rows,
              "rule_correct": sum(row["rule_correct"] for row in rows),
              "correct": sum(row["correct"] for row in rows), "total": len(rows)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
    print(json.dumps({key: value for key, value in report.items() if key not in ("cases", "runtime_files_sha256")}, ensure_ascii=False))
    return 0 if report["correct"] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
