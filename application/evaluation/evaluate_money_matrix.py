"""Aggregate-only regression of frozen confirmation families; do not expose rows for tuning."""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter

owning=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(owning))
from evaluation.synthetic_money_composition import MODULES


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--source-ref',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():
        parser.error('기존 집계를 보존하도록 새 출력 경로를 지정하세요.')
    root=args.source_root.resolve()
    commit=subprocess.check_output(['git','rev-parse',args.source_ref],cwd=owning,text=True).strip()
    names=('api.py','ai_routes.py','modeling.py','documents.py','ocr.py','ocr_reviews.py','store.py','manage.py',
           'clause_links.py','evidence.py','ml.py','deadlines.py','calendar_export.py','security.py','sqlite_snapshot.py')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    for name in names:
        expected=subprocess.check_output(['git','show',commit+':'+name],cwd=owning)
        assert (root/name).read_bytes().replace(b'\r\n',b'\n')==expected.replace(b'\r\n',b'\n'),name
    sys.path.insert(0,str(root))
    import torch
    from documents import parse
    from evidence import choose_evidence
    from ml import retrieval_context
    from modeling import LocalModel
    torch.set_num_threads(4)
    os.environ.update(AI_ALLOW_OPENAI='0',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    model=LocalModel(os.environ['AI_LOCAL_MODEL'],os.environ['AI_LOCAL_ADAPTER'],device='cpu',embedding_path=os.environ['AI_LOCAL_EMBED_MODEL'])
    started=perf_counter();groups=[]
    for name in (*MODULES, 'synthetic_contract_amount_kinds', 'synthetic_money_units', 'synthetic_money_notation',
                 'synthetic_money_net_questions','synthetic_date_question_forms','synthetic_attached_deadlines',
                 'synthetic_duty_question_endings','synthetic_deadline_request_frames'):
        examples=importlib.import_module('evaluation.'+name).cases('confirmation')
        metrics=dict(n=0,correct=0,positive_n=0,correct_citations=0,unnecessary_abstentions=0,
                     wrong_positive_citations=0,negative_n=0,false_citations=0,missing_required_review=0)
        for row in examples:
            blocks,_=parse('synthetic.txt',row['source'].encode())
            hits=retrieval_context(blocks,row['question'],model)
            quote,refs=choose_evidence(model,row['question'],hits,source_blocks=blocks)
            ids=[ref['id'] for ref in refs];positive=bool(row['expected_quote'])
            if quote:
                assert any(quote in ref['text'] for ref in refs)
            correct=quote==row['expected_quote'] and (ids==row['expected_ref_ids'] if quote else set(row['required_review_ids']).issubset(ids))
            delta=dict(n=1,correct=int(correct),positive_n=int(positive),correct_citations=int(positive and correct),
                       unnecessary_abstentions=int(positive and not quote),wrong_positive_citations=int(positive and bool(quote) and not correct),
                       negative_n=int(not positive),false_citations=int(not positive and bool(quote)),missing_required_review=int(not positive and not quote and not correct))
            metrics={key:value+delta[key] for key,value in metrics.items()}
        group={'module':name,'metrics':metrics,'cases_module_sha256':sha(owning/'evaluation'/(name+'.py')),
               'corpus_sha256':hashlib.sha256(json.dumps(examples,sort_keys=True,ensure_ascii=False).encode()).hexdigest()}
        groups.append(group);print(json.dumps(group),flush=True)
    totals={key:sum(group['metrics'][key] for group in groups) for key in groups[0]['metrics']}
    report={'synthetic':True,'actual_local_qwen_e5':True,'independent_accuracy_evaluation':False,
            'purpose':'Aggregate-only regression after policy freeze; individual rows not printed or saved',
            'source_commit':commit,'runtime_files_sha256':{name:sha(root/name) for name in names},'harness_sha256':sha(Path(__file__)),
            'groups':groups,'totals':totals,'elapsed_seconds':round(perf_counter()-started,3),'completed':True}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:
        json.dump(report,stream,ensure_ascii=False,indent=2)
    print(json.dumps({'completed':True,'totals':totals}),flush=True)


if __name__=='__main__':
    main()
