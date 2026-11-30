"""Explain aggregate source-scope transitions without showing any protected row content."""
import argparse
from collections import Counter
import hashlib,importlib,json,os
from pathlib import Path
import subprocess,sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--source-ref',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error('새 출력 경로를 지정하세요.')
    owning=Path(__file__).resolve().parents[1];root=args.source_root.resolve()
    commit=subprocess.check_output(['git','rev-parse',args.source_ref],cwd=owning,text=True).strip()
    for name in ('evidence.py','modeling.py','clause_links.py','ml.py'):
        assert (root/name).read_bytes().replace(b'\r\n',b'\n')==subprocess.check_output(['git','show',commit+':'+name],cwd=owning).replace(b'\r\n',b'\n')
    sys.path.insert(0,str(root))
    import torch,evidence
    from ml import retrieval_context
    from modeling import LocalModel
    from rag_evaluate import materialize
    torch.set_num_threads(4)
    os.environ.update(AI_ALLOW_OPENAI='0',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    model=LocalModel(os.environ['AI_LOCAL_MODEL'],os.environ['AI_LOCAL_ADAPTER'],device='cpu',embedding_path=os.environ['AI_LOCAL_EMBED_MODEL'])
    groups=[];totals=Counter()
    for suite in ('guard','roles','calendar','parties'):
        fixture=importlib.import_module('rag_'+suite+'_holdout');counts=Counter()
        documents=list(materialize(fixture.CASES,fixture.DISTRACTORS))
        for row,blocks,gold,ids in documents:
            blocks=[dict(b,box=None) for b in blocks];question=row['question']
            hits=retrieval_context(blocks,question,model)
            retrieved,_=evidence.choose_evidence(model,question,hits)
            full,_=evidence.choose_evidence(model,question,hits,source_blocks=blocks)
            counts['n']+=1
            if not ids:continue
            counts['positive_n']+=1
            if retrieved==gold and not full:
                counts['retrieved_correct_to_full_hold']+=1
                reasons=[]
                def trace(frame,event,arg):
                    if frame.f_code is evidence.guarded_evidence.__code__:
                        if event=='return':
                            state=frame.f_locals
                            reasons.append('denial_or_literal_condition' if state.get('denials') else
                                           'ambiguous_clause_title' if state.get('titles') else
                                           'linked_condition_or_exception' if state.get('conditions') else
                                           'conflicting_deadline_candidates' if len(state.get('deadline_blocks',{}))>1 else
                                           'other_guard_return')
                        return trace
                    return None
                previous=sys.gettrace();sys.settrace(trace)
                try:evidence.guarded_evidence(question,hits,source_blocks=blocks)
                finally:sys.settrace(previous)
                counts.update('extra_hold_reason_'+reason for reason in reasons)
            elif not retrieved and full==gold:counts['retrieved_hold_to_full_correct']+=1
        totals.update(counts)
        groups.append({'suite':suite,'counts':dict(counts),'corpus_sha256':hashlib.sha256(json.dumps(documents,sort_keys=True,ensure_ascii=False).encode()).hexdigest()})
    report={'synthetic':True,'source_commit':commit,'actual_local_qwen_e5':True,'completed':True,
            'individual_cases_printed_or_saved':False,'product_policy_changed':False,
            'purpose':'Aggregate direct-function branch diagnosis; no label revision or protected-case tuning',
            'harness_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'groups':groups,'totals':dict(totals)}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
    print(json.dumps({'totals':dict(totals),'completed':True}),flush=True)


if __name__=='__main__':main()
