"""Aggregate pipeline diagnostics only; never emit protected questions, sources, answers or row IDs."""
import argparse
from collections import Counter
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--source-ref',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error('새 출력 경로를 지정하세요.')
    root=args.source_root.resolve()
    owning=Path(__file__).resolve().parents[1]
    commit=subprocess.check_output(['git','rev-parse',args.source_ref],cwd=owning,text=True).strip()
    names=('api.py','ai_routes.py','modeling.py','documents.py','ocr.py','ocr_reviews.py','store.py','manage.py',
           'clause_links.py','evidence.py','ml.py','deadlines.py','calendar_export.py','security.py','sqlite_snapshot.py')
    for name in names:
        blob=subprocess.check_output(['git','show',commit+':'+name],cwd=owning).replace(b'\r\n',b'\n')
        assert (root/name).read_bytes().replace(b'\r\n',b'\n')==blob,name
    sys.path.insert(0,str(root))
    import torch
    import evidence
    from ml import retrieval_context
    from modeling import LocalModel
    from rag_evaluate import materialize
    torch.set_num_threads(4)
    os.environ.update(AI_ALLOW_OPENAI='0',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    model=LocalModel(os.environ['AI_LOCAL_MODEL'],os.environ['AI_LOCAL_ADAPTER'],device='cpu',embedding_path=os.environ['AI_LOCAL_EMBED_MODEL'])
    groups=[]
    for suite in ('guard','roles','calendar','parties'):
        fixture=importlib.import_module('rag_'+suite+'_holdout')
        documents=list(materialize(fixture.CASES,fixture.DISTRACTORS))
        counters={'retrieved_only':Counter(),'full_source':Counter()}
        errors=Counter();returns=Counter();features=Counter()
        for row,blocks,gold,ids in documents:
            question=row['question'];positive=bool(ids)
            blocks=[dict(block,box=None) for block in blocks]
            hits=retrieval_context(blocks,question,model)
            raw=evidence.candidates(question,hits)
            guarded,_=evidence.guarded_evidence(question,hits)
            def has_gold(offers):return any(o['id'] in ids and o['quote']==gold for o in offers)
            for mode,source in (('retrieved_only',None),('full_source',blocks)):
                quote,refs=evidence.choose_evidence(model,question,hits,source_blocks=source)
                exact=quote==gold and [ref['id'] for ref in refs]==ids
                semantic=quote==gold and ([ref['id'] for ref in refs]==ids if positive else not quote)
                c=counters[mode]
                c.update(n=1,positive_n=int(positive),negative_n=int(not positive),strict_correct=int(exact),
                         quote_accuracy_correct=int(semantic),correct_citations=int(positive and exact),
                         unnecessary_abstentions=int(positive and not quote),false_citations=int(not positive and bool(quote)),
                         empty_answer_with_review_refs=int(not quote and bool(refs)))
                if mode!='retrieved_only' or exact:continue
                category=('retrieval_miss' if not set(ids)&{h['id'] for h in hits} else
                          'raw_candidate_projection' if not has_gold(raw) else
                          'guard_rejected_gold' if not has_gold(guarded) else 'model_selection') if positive else 'negative_false_citation'
                errors[category]+=1
                features['error_temporal_question_'+str(evidence.temporal_question(question))]+=1
                actors=evidence.explicit_actors(question,question=True)
                features['error_question_actor_count_'+str(min(len(actors),2))]+=1
                scope=evidence.duty_scope(question,actors) if evidence.temporal_question(question) else None
                features['error_scope_has_action_'+str(bool(scope and scope[1]))]+=1
                features['error_literal_object_'+str(bool(evidence.literal_question_object(question,actors)))]+=1
                if positive and scope and not scope[1]:
                    target=''.join(scope[2])
                    for name,pattern in (
                        ('known_action_prefix',r'^(?:'+'|'.join(evidence._DUTY_ACTIONS)+r')'),
                        ('request_prefix',r'^(?:알려|설명|정리|말해|답해|찾아|보여|확인)'),
                        ('when_word',r'언제|몇|무슨|어느'),
                        ('date_field',r'기한|시한|일자|날짜|시점|시기|마감|기일|날')):
                        features['no_action_target_'+name+'_'+str(bool(__import__('re').search(pattern,target)))]+=1
                if positive:
                    literal=evidence.literal_question_object(question,actors)
                    for block in hits:
                        if block['id'] not in ids:continue
                        segments=evidence.ENDING.split(block['text'])
                        features['gold_block_related_condition_'+str(any(
                            (evidence._CONDITIONAL_BRANCH.search(s) or evidence._DUTY_DENIAL.search(s))
                            and not evidence.independent_condition(s,scope,actors,literal) for s in segments))]+=1
                        for segment in segments:
                            if gold not in segment:continue
                            subjects=evidence.explicit_actors(segment)
                            features['gold_source_subject_count_'+str(min(len(subjects),2))]+=1
                            if actors and actors!=subjects:
                                features['actor_mismatch_source_count_'+str(min(len(subjects),2))]+=1
                                features['actor_mismatch_document_alias_marker_'+str(any(
                                    __import__('re').search(r'이하|뜻한다|칭한다|라\s*한다|정의',b['text']) for b in blocks))]+=1
                            gates={'duty_scope_matches':bool(evidence.matches_duty(segment,scope)),
                                   'subject_matches':bool(not actors or actors==subjects),
                                   'multiple_source_subjects':len(subjects)>1,
                                   'source_non_duty':bool(evidence.NON_DUTY.search(segment)),
                                   'affirmative_duty_signal':bool(evidence.DUTY.search(segment) or evidence._AFFIRMATIVE_DUTY.search(segment)),
                                   'source_condition':bool(evidence._CONDITIONAL_BRANCH.search(segment)),
                                   'source_nonbinding_predicate':bool(evidence._NONBINDING_PREDICATE.search(segment))}
                            for name,value in gates.items():features['gold_gate_'+name+'_'+str(value)]+=1
                terminal=[]
                def trace(frame,event,arg):
                    if frame.f_code.co_name=='guarded_evidence' and Path(frame.f_code.co_filename).resolve()==(root/'evidence.py').resolve():
                        if event=='return':terminal.append(frame.f_lineno)
                        return trace
                    return None
                sys.settrace(trace)
                try:evidence.guarded_evidence(question,hits)
                finally:sys.settrace(None)
                returns.update(map(str,terminal))
        group={'suite':suite,'corpus_sha256':hashlib.sha256(json.dumps(documents,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
               'metrics':{mode:dict(values) for mode,values in counters.items()},'error_stages':dict(errors),
               'error_features_aggregate':dict(features),'guard_return_lines_aggregate':dict(returns)}
        groups.append(group)
        print(json.dumps(group),flush=True)
    totals={mode:{key:sum(g['metrics'][mode].get(key,0) for g in groups) for key in groups[0]['metrics'][mode]}
            for mode in ('retrieved_only','full_source')}
    assert totals['retrieved_only']['n']==60
    report={'synthetic':True,'source_commit':commit,'individual_cases_printed_or_saved':False,
            'purpose':'Aggregate diagnosis only, not benchmark revision or permission to tune on protected rows',
            'full_source_scoring_note':'Quote accuracy permits review refs on an empty answer; strict historical scoring also recorded',
            'api_metadata_note':'Add box=None to the materialized source blocks for the API source-scope helper; original corpus hash retained.',
            'runtime_files_sha256':{name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in names},
            'harness_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'groups':groups,'totals':totals,'completed':True}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
    print(json.dumps({'totals':totals}),flush=True)


if __name__=='__main__':main()
