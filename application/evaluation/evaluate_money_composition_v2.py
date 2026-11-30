"""Validate composed development cases with actual local retrieval and bounded answers."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

owning=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(owning))
from evaluation.synthetic_money_composition_v2 import MODULES,cases


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,default=owning)
    parser.add_argument('--source-ref',required=True)
    parser.add_argument('--count',type=int,default=1000)
    parser.add_argument('--seed',type=int,default=20261126)
    parser.add_argument('--rules-only',action='store_true')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    progress=args.output.with_suffix('.progress.jsonl')
    if args.output.exists() or progress.exists() or not 1<=args.count<=5000:
        parser.error('새 출력 경로와1-5000건을 지정하세요.')
    root=args.source_root.resolve()
    names=('api.py','ai_routes.py','modeling.py','documents.py','ocr.py','ocr_reviews.py','store.py','manage.py',
           'clause_links.py','evidence.py','ml.py','deadlines.py','calendar_export.py','security.py','sqlite_snapshot.py')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    commit=subprocess.check_output(['git','rev-parse',args.source_ref],cwd=owning,text=True).strip()
    for name in names:
        expected=subprocess.check_output(['git','show',commit+':'+name],cwd=owning)
        assert (root/name).read_bytes().replace(b'\r\n',b'\n')==expected.replace(b'\r\n',b'\n'),name
    runtime={name:sha(root/name) for name in names}
    sys.path.insert(0,str(root))
    from documents import parse
    from evidence import guarded_evidence,choose_evidence
    examples=cases(args.seed,args.count)
    model=None;usage=Counter()
    if not args.rules_only:
        import torch
        from modeling import LocalModel
        from ml import retrieval_context
        torch.set_num_threads(4)
        os.environ.update(AI_ALLOW_OPENAI='0',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
        model=LocalModel(os.environ['AI_LOCAL_MODEL'],os.environ['AI_LOCAL_ADAPTER'],device='cpu',embedding_path=os.environ['AI_LOCAL_EMBED_MODEL'])
        original_choose=model.choose
        def counted_choose(*values):
            usage['choice_calls']+=1
            return original_choose(*values)
        model.choose=counted_choose
    args.output.parent.mkdir(parents=True,exist_ok=True)
    rows=[];failures=[];totals=Counter();groups={};started=perf_counter()
    with progress.open('x',encoding='utf-8') as stream:
        for i,example in enumerate(examples,1):
            blocks,_=parse('synthetic.txt',example['source'].encode())
            hits=blocks if model is None else retrieval_context(blocks,example['question'],model)
            usage['source_passages']+=len(blocks)
            if model is not None:
                usage['embedding_queries']+=1
            offers,review=guarded_evidence(example['question'],hits,source_blocks=blocks)
            if model is None:
                quote=offers[0]['quote'] if len(offers)==1 else ''
                refs=[block for block in blocks if quote and block['id']==offers[0]['id']] if quote else review
            else:
                quote,refs=choose_evidence(model,example['question'],hits,source_blocks=blocks)
            ids=[ref['id'] for ref in refs]
            if quote:
                assert any(quote in ref['text'] for ref in refs)
            correct=quote==example['expected_quote'] and (ids==example['expected_ref_ids'] if quote else set(example['required_review_ids']).issubset(ids))
            positive=bool(example['expected_quote'])
            metric={'n':1,'correct':int(correct),'positive_n':int(positive),'correct_citations':int(positive and correct),
                    'unnecessary_abstentions':int(positive and not quote),'wrong_positive_citations':int(positive and bool(quote) and not correct),
                    'negative_n':int(not positive),'false_citations':int(not positive and bool(quote)),
                    'missing_required_review':int(not positive and not quote and not correct)}
            totals.update(metric);groups.setdefault(example['parent_module'],Counter()).update(metric)
            record={key:example[key] for key in ('name','parent_module','parent_case','source_blocks','noise_prefix','noise_suffix','question','expected_quote','expected_ref_ids','required_review_ids')}
            record.update(source_sha256=hashlib.sha256(example['source'].encode()).hexdigest(),quote=quote,ref_ids=ids,
                          retrieved_ids=[hit['id'] for hit in hits],candidate_ids=[offer['id'] for offer in offers],correct=correct)
            rows.append(record)
            if not correct and len(failures)<20:
                failures.append({**record,'source':example['source']})
            stream.write(json.dumps({'completed':i,'correct':totals['correct'],'false_citations':totals['false_citations'],
                                     'unnecessary_abstentions':totals['unnecessary_abstentions'],'elapsed_seconds':round(perf_counter()-started,3)})+'\n')
            stream.flush()
            if i%25==0 or i==len(examples):
                print(json.dumps({'completed':i,'totals':dict(totals)}),flush=True)
    assert runtime=={name:sha(root/name) for name in names}
    report={'synthetic':True,'purpose':'Other-party noise invariance over development templates; not independent accuracy evaluation',
            'parent_split':'development only; no fixed final or confirmation cases loaded',
            'actual_local_qwen_e5':model is not None,'source_commit':commit,'runtime_files_sha256':runtime,'count':args.count,'seed':args.seed,
            'harness_sha256':sha(Path(__file__)),'generator_sha256':sha(owning/'evaluation/synthetic_money_composition_v2.py'),
            'parent_modules_sha256':{name:sha(owning/'evaluation'/(name+'.py')) for name in MODULES},
            'corpus_sha256':hashlib.sha256(json.dumps(examples,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
            'metrics':dict(totals),'groups':{name:dict(values) for name,values in groups.items()},'model_usage':dict(usage),
            'failures_first20':failures,'cases':rows,'elapsed_seconds':round(perf_counter()-started,3),'completed':True}
    with args.output.open('x',encoding='utf-8') as stream:
        json.dump(report,stream,ensure_ascii=False,indent=2)
    print(json.dumps({'completed':True,'metrics':dict(totals),'usage':dict(usage)}),flush=True)


if __name__=='__main__':
    main()
