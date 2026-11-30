"""Compare predeclared synthetic monetary retrieval distractor cases through the actual local query pipeline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from synthetic_money_retrieval import cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--source-ref")
    parser.add_argument("--suite", choices=("development", "confirmation"), default="development")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rules-only", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("기존 결과를 보존하도록 새 출력 경로를 지정하세요.")
    root = args.source_root.resolve()
    owning_repo = Path(__file__).resolve().parents[1]
    runtime_names = ("api.py", "ai_routes.py", "modeling.py", "documents.py", "ocr.py", "ocr_reviews.py", "store.py",
                     "manage.py", "clause_links.py", "evidence.py", "ml.py", "deadlines.py", "calendar_export.py",
                     "security.py", "sqlite_snapshot.py")
    commit = subprocess.check_output(["git", "rev-parse", args.source_ref or "HEAD"], cwd=owning_repo, text=True).strip()
    if args.source_ref:
        for name in runtime_names:
            expected = subprocess.check_output(["git", "show", commit + ":" + name], cwd=owning_repo)
            assert (root / name).read_bytes().replace(b"\r\n", b"\n") == expected.replace(b"\r\n", b"\n"), name
    sys.path.insert(0, str(root))
    from documents import parse
    from evidence import choose_evidence, guarded_evidence
    model = None
    if not args.rules_only:
        import torch
        from modeling import LocalModel
        from ml import retrieval_context
        torch.set_num_threads(4)
        model = LocalModel(os.environ["AI_LOCAL_MODEL"], os.environ["AI_LOCAL_ADAPTER"], device="cpu",
                           embedding_path=os.environ["AI_LOCAL_EMBED_MODEL"])
    rows = []
    examples = list(cases(args.suite))
    corpus = json.dumps(examples, sort_keys=True, ensure_ascii=False).encode()
    for example in examples:
        blocks, _ = parse("synthetic.txt", example["source"].encode())
        hits = blocks if model is None else retrieval_context(blocks, example["question"], model)
        offers, review = guarded_evidence(example["question"], hits, source_blocks=blocks)
        if model is None:
            quote = offers[0]["quote"] if len(offers) == 1 else ""
            refs = [block for block in blocks if offers and block["id"] == offers[0]["id"]] if quote else review
        else:
            quote, refs = choose_evidence(model, example["question"], hits, source_blocks=blocks)
        complete, _ = guarded_evidence(example["question"], blocks, source_blocks=blocks)
        ids = [ref["id"] for ref in refs]
        if quote:
            assert any(quote in ref["text"] for ref in refs)
        correct = (quote == example["expected_quote"] and
                   (ids == example["expected_ref_ids"] if quote else
                    set(example["required_review_ids"]).issubset(ids)))
        rows.append({**example, "quote": quote, "ref_ids": ids, "retrieved_ids": [hit["id"] for hit in hits],
                     "eligible_quotes": [offer["quote"] for offer in offers], "correct": correct,
                     "rule_correct": bool(offers) == bool(example["expected_quote"]),
                     "gold_retrieved": set(example["expected_ref_ids"]).issubset({hit["id"] for hit in hits}),
                     "gold_eligible_after_retrieval": any(offer["quote"] == example["expected_quote"] for offer in offers),
                     "gold_eligible_in_full_source": any(offer["quote"] == example["expected_quote"] for offer in complete)})
    positive = [row for row in rows if row["expected_quote"]]
    negative = [row for row in rows if not row["expected_quote"]]
    metrics = {"n": len(rows), "correct": sum(row["correct"] for row in rows),
               "positive_n": len(positive), "correct_citations": sum(row["correct"] for row in positive),
               "unnecessary_abstentions": sum(not row["quote"] for row in positive),
               "wrong_positive_citations": sum(bool(row["quote"]) and not row["correct"] for row in positive),
               "negative_n": len(negative), "false_citations": sum(bool(row["quote"]) for row in negative),
               "missing_required_review": sum(not row["quote"] and not row["correct"] for row in negative)}
    metrics.update(positive_gold_retrieved=sum(row["gold_retrieved"] for row in positive),
                   positive_gold_eligible_after_retrieval=sum(row["gold_eligible_after_retrieval"] for row in positive),
                   positive_gold_eligible_in_full_source=sum(row["gold_eligible_in_full_source"] for row in positive))
    report = {"synthetic": True, "independent_accuracy_evaluation": False, "suite": args.suite,
              "actual_local_qwen_e5": model is not None, "full_source_scope": True,
              "source_commit": commit, "source_ref_verified": bool(args.source_ref),
              "runtime_files_sha256": {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in runtime_names},
              "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "cases_module_sha256": hashlib.sha256(Path(__file__).with_name("synthetic_money_retrieval.py").read_bytes()).hexdigest(),
              "corpus_sha256": hashlib.sha256(corpus).hexdigest(), "metrics": metrics, "cases": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"suite": args.suite, "metrics": metrics, "corpus_sha256": report["corpus_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

