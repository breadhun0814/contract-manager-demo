"""New same-author development cases for mixed duties, conditions and explicit denials."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def cases():
    question = "매수인의 교정 기록표 제출 기한은?"
    duty = "매수인은 2096-07-14까지 교정 기록표를 제출한다."
    date = "2096-07-14까지"
    other = "다만 정전인 경우 공급자는 예비 부품을 반환한다."
    yield "plain", question, duty, date
    yield "other_action", question, duty + " " + other, date
    yield "other_object_same_action", question, duty + " 다만 정전인 경우 공급자는 배선 도면을 제출하지 않는다.", date
    yield "other_duty_same_actor", question, duty + " 다만 영수증이 누락된 경우 매수인은 대여 보증금을 지급하지 않는다.", date
    yield "preceding_independent_condition", question, other + " " + duty, date
    yield "relative_deadline", question, "매수인은 인수 후 4영업일 이내 교정 기록표를 제출한다. " + other, "4영업일 이내"
    yield "another_target_and_action", "수탁자의 위탁 물품 인도 기한은?", (
        "수탁자는 2097-10-18까지 위탁 물품을 인도한다. "
        "다만 정전인 경우 공급자는 예비 배터리를 반납하지 않는다."), "2097-10-18까지"
    mixed = duty + " 매수인은 2096-07-18까지 배선 도면을 제출한다. 다만 정전인 경우 배선 도면을 제출하지 않는다."
    yield "two_unconditional_duties_other_exception", question, mixed, date
    yield "same_paragraph_exception_on_requested_duty", "매수인의 배선 도면 제출 기한은?", mixed, ""
    yield "omitted_object", question, duty + " 다만 정전인 경우 제출하지 않는다.", ""
    yield "demonstrative_object", question, duty + " 다만 정전인 경우 그 서류를 제출하지 않는다.", ""
    yield "unspaced_generic_object", question, duty + " 다만 정전인 경우 해당문서를 제출하지 않는다.", ""
    yield "conditional_question", "정전인 경우 매수인의 교정 기록표 제출 기한은?", duty + " " + other, ""
    yield "action_only_question", "매수인의 제출 기한은?", duty + " " + other, ""
    yield "another_dutys_date_is_not_borrowed", question, (
        "매수인은 교정 기록표를 제출한다. 다만 정전인 경우 공급자는 2096-07-18까지 예비 부품을 반환한다."), ""
    yield "explicit_denial_same_paragraph", question, duty + " 매수인은 교정 기록표를 제출할 필요가 없다.", ""
    yield "explicit_denial_separate_paragraph", question, duty + "\n매수인은 교정 기록표 제출 의무를 면제받는다.", ""
    yield "explicit_denial_other_actor", question, duty + " 공급자는 교정 기록표를 제출하지 않는다.", date
    yield "unresolved_denial_after_independent_condition", question, duty + " " + other + " 위 제출 의무는 면제한다.", ""
    yield "adjacent_omitted_exception", question, duty + "\n다만 정전인 경우 제출하지 않는다.", ""
    yield "no_obligation", question, duty + " 매수인은 교정 기록표 제출 의무가 없다.", ""
    yield "prohibition_until_date", question, "매수인은 2096-07-14까지 교정 기록표를 제출해서는 안 된다.", ""
    yield "prohibition_question", "매수인이 교정 기록표를 제출할 수 없는 날짜는?", duty, ""
    yield "another_dutys_prohibition", question, duty + " 다만 정전인 경우 공급자는 예비 부품을 반환해서는 안 된다.", date
    yield "unresolved_replacement_condition", question, duty + " 다만 이를 갈음하는 경우 공급자는 예비 부품을 반환한다.", ""
    yield "unresolved_replacement_inside_predicate", question, duty + " 다만 공급자는 이를 대신하여 예비부품을 반환한다.", ""
    yield "party_name_is_not_replacement", question, duty + " 다만 정전인 경우 대신팀은 예비 부품을 반환한다.", date


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--source-ref", help="Verify a snapshot's runtime files against this ref in the harness repository.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--formal-negations", action="store_true", help="Include four additional formal prohibition development cases.")
    args = parser.parse_args()
    root = args.source_root.resolve()
    files = ("api.py", "ai_routes.py", "modeling.py", "documents.py", "ocr.py", "ocr_reviews.py", "store.py",
             "manage.py", "clause_links.py", "evidence.py", "ml.py", "deadlines.py", "calendar_export.py",
             "security.py", "sqlite_snapshot.py")
    if args.source_ref:
        owning_repo = Path(__file__).resolve().parents[1]
        commit = subprocess.check_output(["git", "rev-parse", args.source_ref], cwd=owning_repo, text=True).strip()
        for name in files:
            expected = subprocess.check_output(["git", "show", f"{commit}:{name}"], cwd=owning_repo)
            assert (root / name).read_bytes().replace(b"\r\n", b"\n") == expected.replace(b"\r\n", b"\n"), name
        dirty = None
    else:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=root))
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
    examples = list(cases())
    if args.formal_negations:
        examples.extend(("formal_" + str(i), "매수인의 교정 기록표 제출 기한은?",
                         "매수인은 2096-07-14까지 교정 기록표를 " + ending + ".", "")
                        for i, ending in enumerate(("제출하여서는 아니 된다", "제출해서는 아니 된다",
                                                    "제출을 금한다", "제출하지 아니한다"), 1))
    for name, question, source, expected in examples:
        blocks, _ = parse("fiction.txt", source.encode())
        hits = retrieval_context(blocks, question, model)
        eligible, review = guarded_evidence(question, hits, source_blocks=blocks)
        quote, refs = choose_evidence(model, question, hits, source_blocks=blocks)
        assert not quote or any(quote in ref["text"] for ref in refs)
        rows.append({"case": name, "question": question, "source": source, "expected_quote": expected,
                     "retrieved_ids": [block["id"] for block in hits],
                     "eligible_quotes": [offer["quote"] for offer in eligible],
                     "review_before_model": [block["id"] for block in review],
                     "rule_correct": bool(eligible) == bool(expected),
                     "quote": quote, "ref_ids": [block["id"] for block in refs], "correct": quote == expected})
    report = {"synthetic": True, "purpose": "Same-author development cases, not independent accuracy.",
              "source_commit": commit, "source_dirty": dirty,
              "listed_runtime_files_match_source_ref": bool(args.source_ref),
              "source_files_sha256": {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                                      for name in files},
              "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "model": "Qwen2.5-0.5B-Instruct", "adapter": "qwen-ko-v3", "embedding": "multilingual-e5-small",
              "device": "cpu", "threads": 4, "cases": rows,
              "expected_citations": sum(bool(row["expected_quote"]) for row in rows),
              "rule_correct": sum(row["rule_correct"] for row in rows),
              "correct": sum(row["correct"] for row in rows), "total": len(rows)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
    print(json.dumps({key: value for key, value in report.items() if key not in ("cases", "source_files_sha256")}, ensure_ascii=False))
    return 0 if report["correct"] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
