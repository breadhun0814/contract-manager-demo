import argparse
import hashlib
import json
import statistics
from time import perf_counter

from evidence import candidates, choose_evidence, guarded_candidates
from ml import retrieval_context, retrieval_metrics, save
from modeling import LocalModel
from prompts import check_quote, quote_prompt


def materialize(cases, distractors):
    for index, (case, question, source, expected_index, quote) in enumerate(cases):
        position = index % (len(distractors) + 1)
        texts = [*distractors[:position], *source, *distractors[position:]]
        blocks = [{"id": i, "text": text, "page": i} for i, text in enumerate(texts, 1)]
        ids = [position + 1 + expected_index] if expected_index is not None else []
        assert not ids or quote in blocks[ids[0] - 1]["text"]
        yield {"case":case, "question":question}, blocks, quote, ids


def evaluate(model, contexts, strategy, *, guarded):
    reports = []
    for row, expected, ids, hits, retrieval_time in contexts:
        context = [] if strategy == "no_context" else hits
        start = perf_counter()
        try:
            if strategy == "choice":
                quote, refs = choose_evidence(model, row["question"], context, guarded=guarded)
            else:
                quote, refs = check_quote(model.generate(quote_prompt(row["question"], context)), context)
            found = [ref["id"] for ref in refs]
            valid = True
        except (ValueError, TypeError, AttributeError):
            quote, found, valid = None, [], False
        offered = (guarded_candidates if guarded else candidates)(row["question"], context)
        reports.append({**row,"expected_quote":expected,"expected_ids":ids,"found":found,
                        "quote":quote,"valid":valid,"correct":valid and expected==quote and ids==found,
                        "retrieved":[ref["id"] for ref in context],
                        "gold_in_choices":any(ref["id"] in ids and ref["quote"] == expected for ref in offered) if ids else None,
                        "retrieval_seconds":round(retrieval_time,4) if context else 0,
                        "generation_seconds":round(perf_counter()-start,4)})
    positives = [row for row in reports if row["expected_ids"]]
    negatives = [row for row in reports if not row["expected_ids"]]
    return {"n":len(reports),"answer_accuracy":statistics.mean(r["correct"] for r in reports),
            "positive_accuracy":statistics.mean(r["correct"] for r in positives),
            "no_answer_accuracy":statistics.mean(r["correct"] for r in negatives),
            "invalid_results":sum(not r["valid"] for r in reports),
            "positive_gold_in_choices":statistics.mean(r["gold_in_choices"] for r in positives),
            "median_generation_seconds":statistics.median(r["generation_seconds"] for r in reports),
            "cases":reports}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--embed-model", required=True)
    parser.add_argument("--device", choices=["cpu","cuda"], default="cpu")
    parser.add_argument("--output", required=True)
    parser.add_argument("--suite", choices=["selection","guard","roles","calendar","parties"], default="guard")
    args = parser.parse_args()
    import torch
    torch.set_num_threads(4)
    base = LocalModel(args.model,device=args.device,embedding_path=args.embed_model)
    tuned = LocalModel(args.model,args.adapter,device=args.device,embedding_path=args.embed_model)
    if args.suite == "guard":
        from rag_guard_holdout import CASES, DISTRACTORS
    elif args.suite == "roles":
        from rag_roles_holdout import CASES, DISTRACTORS
    elif args.suite == "calendar":
        from rag_calendar_holdout import CASES, DISTRACTORS
    elif args.suite == "parties":
        from rag_parties_holdout import CASES, DISTRACTORS
    else:
        from rag_holdout import CASES, DISTRACTORS
    documents = list(materialize(CASES, DISTRACTORS))

    def contexts(embedder):
        result = []
        for row, blocks, quote, ids in documents:
            start = perf_counter()
            found = retrieval_context(blocks, row["question"], embedder)
            result.append((row,quote,ids,found,perf_counter()-start))
        return result

    indexed = contexts(base)
    save(args.output, {"synthetic":True,"n":len(documents),"model":args.model,"adapter":args.adapter,
          "embedding":args.embed_model,"device":args.device,"torch":torch.__version__,"suite":args.suite,
          "corpus_sha256":hashlib.sha256(json.dumps(documents,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
          "retrieval":{"keyword":retrieval_metrics(contexts(None)),"e5_hybrid":retrieval_metrics(indexed)},
          "results":{"base_json_no_context":evaluate(base,indexed,"no_context",guarded=False),
                     "base_rag_json":evaluate(base,indexed,"json",guarded=False),
                     "base_rag_unguarded_choice":evaluate(base,indexed,"choice",guarded=False),
                     "base_rag_choice":evaluate(base,indexed,"choice",guarded=args.suite!="selection"),
                     "lora_rag_choice":evaluate(tuned,indexed,"choice",guarded=args.suite!="selection")}})

if __name__ == "__main__":
    main()

