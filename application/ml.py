import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import platform
import random
import statistics
from time import perf_counter

from deadlines import calculate
from documents import citations
from ml_data import splits
from modeling import LocalModel, dialogue, load_model
from prompts import (FIELDS, PROMPT_VERSION, SPAN_PROMPT_VERSION, check_quote,
                     extraction_prompt, parse_json, quote_prompt, span_prompt)

def save(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def train(args, rows):
    import torch
    from peft import LoraConfig, TaskType, get_peft_model
    from transformers import set_seed
    set_seed(23)
    device = args.device
    tokenizer, base = load_model(args.model, device=device)
    model = get_peft_model(base, LoraConfig(task_type=TaskType.CAUSAL_LM, r=8,
        lora_alpha=16, target_modules=["q_proj","v_proj"], lora_dropout=.05)).to(device)
    optimizer = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad), lr=3e-4)

    def loss(row):
        prompt = dialogue(tokenizer, args.prompt(row["blocks"]))
        response = json.dumps({"obligations":row["gold"]}, ensure_ascii=False, separators=(",", ":")) + tokenizer.eos_token
        head = tokenizer.encode(prompt, add_special_tokens=False)
        tail = tokenizer.encode(response, add_special_tokens=False)
        inputs = torch.tensor([head + tail], device=device)
        labels = torch.tensor([[-100] * len(head) + tail], device=device)
        return model(input_ids=inputs, attention_mask=torch.ones_like(inputs), labels=labels).loss

    started = perf_counter()
    losses = []
    model.train()
    model.config.use_cache = False
    order = list(rows["train"])
    random.Random(23).shuffle(order)
    for step in range(args.steps):
        optimizer.zero_grad()
        value = loss(order[step % len(order)])
        if not torch.isfinite(value):
            raise RuntimeError("학습 손실이 유한하지 않습니다.")
        value.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        losses.append(round(value.item(), 6))
        if step == 0 or (step + 1) % 10 == 0 or step + 1 == args.steps:
            print(f"step {step + 1}/{args.steps}: loss {value.item():.4f}", flush=True)
    model.eval()
    with torch.inference_mode():
        valid_loss = statistics.mean(loss(row).item() for row in rows["validation"])
    model.save_pretrained(args.adapter)
    save(args.output, {"model":args.model, "adapter":args.adapter, "seed":23, "device":device,
         "dataset":args.dataset, "prompt":args.prompt_version, "model_revision":args.model_revision,
         "dtype":str(base.dtype), "gpu":torch.cuda.get_device_name(0) if device == "cuda" else None,
         "python":platform.python_version(), "torch":torch.__version__, "steps":args.steps,
         "train_rows":len(order), "validation_rows":len(rows["validation"]),
         "learning_rate":.0003, "rank":8, "loss":losses,
         "validation_loss":round(valid_loss, 6), "seconds":round(perf_counter()-started,3)})

def extraction(model, examples, prompt=extraction_prompt):
    totals = {key: [0,0,0] for key in (*FIELDS,"obligation","evidence","defer")}
    failures, latency = [], []
    valid = 0
    def normalized(value):
        return " ".join(str(value).split())
    def values(items, key):
        if key == "obligation":
            return Counter((normalized(item.get("party","")), normalized(item.get("action",""))) for item in items)
        if key == "evidence":
            return Counter((r["id"], r["quote"]) for item in items for r in item.get("refs", []))
        return Counter(normalized(item.get(key,"")) for item in items if normalized(item.get(key,"")))
    for row in examples:
        started = perf_counter()
        parsed = True
        try:
            actual = parse_json(model.generate(prompt(row["blocks"])))["obligations"]
            if not isinstance(actual, list):
                raise ValueError("invalid schema")
            for item in actual:
                if not isinstance(item, dict) or not isinstance(item.get("action"), str) or not item["action"].strip():
                    raise ValueError("invalid schema")
                for key in FIELDS:
                    if key in item and not isinstance(item[key], str):
                        raise ValueError("invalid field")
                citations([dict(block, page=None, box=None) for block in row["blocks"]], item["refs"])
        except (ValueError, KeyError, TypeError, AttributeError):
            actual, parsed = [], False
        valid += parsed
        latency.append(perf_counter()-started)
        for key, counts in totals.items():
            if key == "defer":
                # Valid extraction with missing actor or open-ended expression requires review.
                uncertain = parsed and any(not item.get("party") or not item.get("deadline_text")
                    or any(word in item.get("deadline_text","") for word in ("협의","즉시","달력일","영업일","합리적","전날","정오","합의"))
                    for item in actual)
                expected, observed = Counter([True] if row["defer"] else []), Counter([True] if uncertain else [])
            else:
                expected, observed = values(row["gold"], key), values(actual, key)
            counts[0] += sum((expected & observed).values())
            counts[1] += sum((observed - expected).values())
            counts[2] += sum((expected - observed).values())
        if not parsed or actual != row["gold"]:
            failures.append({"contract":row["contract"],"kind":"mismatch" if parsed else "invalid JSON/schema/evidence",
                             "expected":row["gold"],"actual":actual})
    def metric(tp, fp, fn):
        return {"tp":tp,"fp":fp,"fn":fn,"precision":tp/(tp+fp) if tp+fp else None,
                "recall":tp/(tp+fn) if tp+fn else None,"f1":2*tp/(2*tp+fp+fn) if tp+fp+fn else None}
    return {"metrics": {key:metric(*counts) for key, counts in totals.items()},
            "valid_rate":valid/len(examples), "exact_case_accuracy":1-len(failures)/len(examples),
            "median_seconds":round(statistics.median(latency),3), "failures":failures}

def rag(model, embedder, examples, use_rag):
    from ai_routes import index, search
    from contextlib import closing
    from qdrant_client import QdrantClient
    results = []
    for i,row in enumerate(examples, 1):
        target = row["blocks"][0]
        others = [r["blocks"][0] for r in examples if r is not row]
        blocks = [dict(b,id=j,page=1) for j,b in enumerate([*others,target], 1)]
        text = row["gold"][0]["action"] + "의 기한 표현은?" if row["gold"] else "정해진 의무 기한이 있는가?"
        expected_quote = row["gold"][0]["deadline_text"] if row["gold"] else ""
        expected_ids = [len(blocks)] if expected_quote else []
        started = perf_counter()
        if use_rag:
            with closing(QdrantClient(":memory:")) as client:
                version = {"id":i,"contract_id":i}
                index(client,"clauses",version,blocks,embedder)
                context = search(client,"clauses",version,blocks,text,embedder)
        else:
            context = []
        try:
            response = parse_json(model.generate(
                '문단에서 기한 원문을 찾아 JSON {"quote":"","citations":[]}로 답한다. '
                '근거가 없으면 빈 인용과 빈 배열을 반환한다.\n' +
                json.dumps({"question":text,"evidence":context},ensure_ascii=False)))
            ids, quote = response.get("citations"), response.get("quote")
            valid = isinstance(ids,list) and isinstance(quote,str) and all(
                type(value) is int and value in {b["id"] for b in context} for value in ids)
        except (ValueError, TypeError):
            valid, ids, quote = False, None, None
        results.append({"contract":row["contract"],"valid":valid,
            "quote_correct":valid and quote==expected_quote,"citations_correct":valid and ids==expected_ids,
            "retrieved_ids":[b["id"] for b in context],"expected_ids":expected_ids,
            "expected_quote":expected_quote,"response_quote":quote,"response_citations":ids,
            "seconds":round(perf_counter()-started,3)})
    return {"n":len(results),"answer_accuracy":sum(r["quote_correct"] for r in results)/len(results),
            "citation_accuracy":sum(r["citations_correct"] for r in results)/len(results),
            "median_seconds":statistics.median(r["seconds"] for r in results),"cases":results}

DISTRACTORS = (
    "기한이라는 말은 계약서에서 별도로 정의된 용어이다.",
    "안내 통지는 안내판에 게시될 수 있다.",
    "수량이 모자라면 예비 상자를 닫는다. 완료일은 미정이다.",
    "기간이 만료되어도 공동 방문 회의는 권고 사항이다.",
    "보관 내역은 편의상 편집할 수 있다.",
    "일정 기준표에는 감리 마감 2040-01-17이 기재된다.",
    "통계의 기준일은 보고서 제목 줄에 쓴다.",
    "보고서 저장 경로는 별지에 따로 적을 수 있다.",
)


def rag_corpus(row, index):
    clauses = list(DISTRACTORS)
    position = index % (len(clauses) + 1)
    clauses[position:position] = [block["text"] for block in row["blocks"]]
    snippets = [{"id": i, "text": text, "page": i} for i, text in enumerate(clauses, 1)]
    first = row["gold"][0] if row["gold"] else {}
    expected = first.get("deadline_text", "")
    ids = [position + ref["id"] for ref in first.get("refs", []) if expected and expected in ref["quote"]]
    if expected and not ids:
        raise ValueError("RAG 정답 인용 위치를 확인할 수 없습니다.")
    return snippets, expected, ids


def retrieval_context(blocks, question, embedder):
    from contextlib import closing
    from qdrant_client import QdrantClient
    from ai_routes import index, lexical_scores, pick_blocks, search
    if embedder is None:
        return pick_blocks(blocks, lexical_scores(blocks, question))
    with closing(QdrantClient(":memory:")) as client:
        version = {"id":1,"contract_id":1}
        index(client, "clauses", version, blocks, embedder)
        return search(client, "clauses", version, blocks, question, embedder)


def build_contexts(examples, embedder):
    contexts = []
    for index, row in enumerate(examples):
        blocks, expected, ids = rag_corpus(row, index)
        started = perf_counter()
        hits = retrieval_context(blocks, row["query"], embedder)
        contexts.append((row, expected, ids, hits, perf_counter() - started))
    return contexts


def retrieval_metrics(contexts):
    positives = [(set(ids), [hit["id"] for hit in hits])
                 for _, _, ids, hits, _ in contexts if ids]
    if not positives:
        return None
    return {"queries":len(positives),
            "recall_at_4":statistics.mean(len(expected.intersection(found))/len(expected)
                                           for expected, found in positives),
            "mrr_at_4":statistics.mean(next((1/i for i, id_ in enumerate(found, 1) if id_ in expected), 0)
                                       for expected, found in positives),
            "median_retrieval_seconds":round(statistics.median(context[-1] for context in contexts),3)}


def grounded_eval(model, contexts, with_context):
    results = []
    for row, expected, ids, hits, search_seconds in contexts:
        context = hits if with_context else []
        started = perf_counter()
        try:
            quote, refs = check_quote(model.generate(quote_prompt(row["query"], context)), context)
            valid = True
        except (ValueError, TypeError):
            quote, refs, valid = None, [], False
        observed = [ref["id"] for ref in refs]
        results.append({"contract":row["contract"],"question":row["query"],"valid":valid,
            "quote_correct":valid and quote==expected,"citations_correct":valid and observed==ids,
            "retrieved_ids":[b["id"] for b in context],"expected_ids":ids,"expected_quote":expected,
            "response_quote":quote,"response_citations":observed,
            "generation_seconds":round(perf_counter()-started,3),
            "retrieval_seconds":round(search_seconds,3) if with_context else 0})
    return {"n":len(results),"answer_accuracy":statistics.mean(r["quote_correct"] for r in results),
            "citation_accuracy":statistics.mean(r["citations_correct"] for r in results),
            "median_generation_seconds":statistics.median(r["generation_seconds"] for r in results),
            "cases":results}

def evaluate(args, rows):
    import torch
    options = {"device": args.device, "embedding_path": args.embed_model, "max_new_tokens": args.max_new_tokens}
    base = LocalModel(args.model, **options)
    adapted = LocalModel(args.model, args.adapter, **options)
    test = rows[args.split]
    calendar = {"weekend":[5,6],"holidays":[]}
    dates = [calculate(row["rule"], {}, calendar)[0] == row["due"] for row in test]
    report = {"synthetic":True,"splits":{key:len(value) for key,value in rows.items()},
        "model":args.model,"adapter":args.adapter,"prompt":args.prompt_version,"device":args.device,
        "dataset":args.dataset,"split":args.split,"embedding_path":args.embed_model,"model_revision":args.model_revision,
        "max_new_tokens":args.max_new_tokens,
        "gpu":torch.cuda.get_device_name(0) if args.device=="cuda" else None,
        "platform":platform.platform(),"python":platform.python_version(),"torch":torch.__version__,
        "split_sha256":hashlib.sha256(json.dumps(test,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
        "deadline_gold_rule_accuracy":sum(dates)/len(dates),
        "extraction":{"base":extraction(base,test,args.prompt),"lora":extraction(adapted,test,args.prompt)}}
    if not args.skip_rag and args.dataset == "legacy":
        report["rag"] = {"base_only":rag(base,base,test,False),"base_rag":rag(base,base,test,True),
                         "lora_rag":rag(adapted,base,test,True)}
    elif not args.skip_rag:
        hidden = LocalModel(args.model)
        contexts = build_contexts(test, base)
        report["retrieval"] = {"keyword":retrieval_metrics(build_contexts(test, None)),
                               "chat_hidden_hybrid":retrieval_metrics(build_contexts(test, hidden))}
        if args.embed_model:
            report["retrieval"]["e5_hybrid"] = retrieval_metrics(contexts)
        report["rag"] = {"base_only":grounded_eval(base,contexts,False),
                         "base_rag":grounded_eval(base,contexts,True),
                         "lora_rag":grounded_eval(adapted,contexts,True)}
    save(args.output, report)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["validate","train","evaluate","infer","export-development"])
    parser.add_argument("--model")
    parser.add_argument("--adapter")
    parser.add_argument("--steps", type=int, default=12)
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--device", choices=["cpu","cuda","auto"])
    parser.add_argument("--dataset", choices=["legacy","ko-2026-11-v2","ko-2026-11-v3","ko-2026-11-v4"], default="legacy")
    parser.add_argument("--split", choices=["validation","test"], default="test")
    parser.add_argument("--embed-model")
    parser.add_argument("--max-new-tokens", type=int)
    parser.add_argument("--model-revision")
    parser.add_argument("--skip-rag", action="store_true")
    parser.add_argument("--output", default="runs/report.json")
    parser.add_argument("--clause")
    args = parser.parse_args()
    if args.dataset == "legacy":
        rows = splits()
        args.prompt, args.prompt_version = extraction_prompt, PROMPT_VERSION
        args.max_new_tokens = args.max_new_tokens or 192
    else:
        if args.dataset == "ko-2026-11-v4":
            from ml_corpus_v4 import parts
        elif args.dataset == "ko-2026-11-v3":
            from ml_corpus_v3 import parts
        else:
            from ml_corpus import parts
        rows = parts(include_test=args.task == "validate" or (args.task == "evaluate" and args.split == "test"))
        args.prompt, args.prompt_version = span_prompt, SPAN_PROMPT_VERSION
        args.max_new_tokens = args.max_new_tokens or 384
    if args.task == "validate":
        print({key:len(value) for key,value in rows.items()})
        return
    if args.task == "export-development":
        save(args.output, {key:rows[key] for key in ("train","validation")})
        return
    if not args.model:
        parser.error("--model is required")
    import torch
    torch.set_num_threads(4)
    if args.cpu and args.device not in (None, "cpu"):
        parser.error("--cpu cannot be combined with a non-CPU device")
    args.device = args.device or ("auto" if args.task == "train" and not args.cpu else "cpu")
    if args.device == "auto":
        args.device = "cuda" if torch.cuda.is_available() else "cpu"
    if args.device == "cuda" and not torch.cuda.is_available():
        parser.error("CUDA is unavailable in this PyTorch installation")
    if not 1 <= args.max_new_tokens <= 1024:
        parser.error("--max-new-tokens must be between 1 and 1024")
    if args.task == "infer":
        if not args.clause:
            parser.error("--clause is required")
        model = LocalModel(args.model,args.adapter,device=args.device,max_new_tokens=args.max_new_tokens)
        print(model.generate(args.prompt([{"id":1,"text":args.clause}])))
    elif not args.adapter or args.steps < 1:
        parser.error("--adapter and positive --steps are required")
    elif args.task == "train":
        train(args, rows)
    else:
        evaluate(args, rows)

if __name__ == "__main__":
    main()

