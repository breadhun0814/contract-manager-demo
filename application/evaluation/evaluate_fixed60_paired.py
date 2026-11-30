"""Aggregate an existing fixed suite after code freeze; do not expose cases for tuning."""
import argparse
import subprocess
import hashlib
import importlib
import importlib.util
from collections import Counter
import json
import os
from pathlib import Path
import sys
from time import perf_counter

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source-root',type=Path,default=Path(__file__).resolve().parents[1])
parser.add_argument('--baseline-root',type=Path,required=True)
parser.add_argument('--frozen-ref',required=True)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--allow-runtime-difference',action='append',default=[],choices=('ai_routes.py','clause_links.py'),
                    help='Record a reviewed helper-source difference; verify its effect on the paired evaluator separately.')
args=parser.parse_args()
source=args.source_root.resolve()
baseline=args.baseline_root.resolve()
for runtime_file in ('api.py','ai_routes.py','modeling.py','documents.py','ocr.py','ocr_reviews.py','store.py','manage.py',
                     'clause_links.py','evidence.py','ml.py','deadlines.py','calendar_export.py','security.py','sqlite_snapshot.py'):
    expected=subprocess.check_output(['git','show',args.frozen_ref+':'+runtime_file],cwd=source)
    assert (source/runtime_file).read_bytes().replace(b'\r\n',b'\n') == expected.replace(b'\r\n',b'\n'),runtime_file
sys.path.insert(0,str(source))
import torch
from rag_evaluate import evaluate, materialize
from ml import retrieval_context
from modeling import LocalModel
from tests.runtime_metadata import source_metadata

torch.set_num_threads(4)
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',AI_ALLOW_OPENAI='0')
model=LocalModel(os.environ['AI_LOCAL_MODEL'],os.environ['AI_LOCAL_ADAPTER'],device='cpu',
                 embedding_path=os.environ['AI_LOCAL_EMBED_MODEL'])
output=args.output
output.parent.mkdir(parents=True,exist_ok=True)
assert not output.exists()
original=json.loads((source/'evaluation/rag-cpu-comparison-20261124.json').read_text(encoding='utf-8'))
other_runtime_differences=[]
for runtime_file in source_metadata(source/'rag_evaluate.py')['runtime_files_sha256']:
    if runtime_file != 'evidence.py':
        if (source/runtime_file).read_text(encoding='utf-8') != (baseline/runtime_file).read_text(encoding='utf-8'):
            assert runtime_file in args.allow_runtime_difference,runtime_file
            other_runtime_differences.append(runtime_file)
spec=importlib.util.spec_from_file_location('paired_baseline_evidence',baseline/'evidence.py')
old_evidence=importlib.util.module_from_spec(spec)
spec.loader.exec_module(old_evidence)
import rag_evaluate as official
current_functions=(official.candidates,official.guarded_candidates,official.choose_evidence)
transitions=Counter()
before_totals=Counter()
after_totals=Counter()
groups=[]
answer_scope_groups=[]
started=perf_counter()
for suite in ('guard','roles','calendar','parties'):
    fixtures=importlib.import_module('rag_'+suite+'_holdout')
    documents=list(materialize(fixtures.CASES,fixtures.DISTRACTORS))
    corpus_sha=hashlib.sha256(json.dumps(documents,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    previous=next(item for item in original['groups'] if 'duty' in item['file'] and item['suite']==suite)
    reference=source/previous['file']
    if not reference.is_file():
        reference=source/'evaluation'/Path(previous['file']).name
    old=json.loads(reference.read_text(encoding='utf-8'))
    assert old['corpus_sha256']==corpus_sha
    contexts=[]
    for row,blocks,quote,ids in documents:
        begin=perf_counter()
        hits=retrieval_context(blocks,row['question'],model)
        contexts.append((row,quote,ids,hits,perf_counter()-begin))
    official.candidates,official.guarded_candidates,official.choose_evidence=(old_evidence.candidates,old_evidence.guarded_candidates,old_evidence.choose_evidence)
    prior=evaluate(model,contexts,'choice',guarded=True).pop('cases')
    official.candidates,official.guarded_candidates,official.choose_evidence=current_functions
    result=evaluate(model,contexts,'choice',guarded=True)
    rows=result.pop('cases')
    def state(row):
        return 'correct' if row['correct'] else 'abstained' if not row['quote'] else 'wrong_citation'
    for previous,current in zip(prior,rows,strict=True):
        kind='positive' if current['expected_ids'] else 'negative'
        transitions[kind+':'+state(previous)+'->'+state(current)]+=1
        before_totals[kind+':'+state(previous)]+=1
        after_totals[kind+':'+state(current)]+=1
    # These are aggregate-only checks. Individual question/source/answer rows stay unprinted.
    positives=[row for row in rows if row['expected_ids']]
    negatives=[row for row in rows if not row['expected_ids']]
    metrics={'suite':suite,'n':len(rows),'correct':sum(row['correct'] for row in rows),
             'positive_n':len(positives),'correct_quotes':sum(row['correct'] for row in positives),
             'abstained_positives':sum(not row['quote'] for row in positives),
             'negative_n':len(negatives),'correct_abstentions':sum(row['correct'] for row in negatives),
             'false_quotes':sum(bool(row['quote']) for row in negatives),
             'corpus_sha256':corpus_sha,'corpus_matches_previous_run':True,
             'official_evaluator_aggregate':result}
    groups.append(metrics)
    answer_scope_groups.append({'suite':suite,'n':len(rows),
        'correct_including_review_refs':sum(row['correct'] if row['expected_ids'] else row['valid'] and not row['quote'] for row in rows),
        'negative_review_ref_difference':sum(row['valid'] and not row['quote'] and bool(row['found']) for row in negatives)})
    print(json.dumps(metrics),flush=True)
totals={key:sum(group[key] for group in groups) for key in
        ('n','correct','positive_n','correct_quotes','abstained_positives','negative_n','correct_abstentions','false_quotes')}
assert totals['n']==60
report={'synthetic':True,'evaluation_only_after_code_freeze':True,'tuned_on_these_results':False,
        'independent_enterprise_accuracy_evaluation':False,
        'case_rows_not_exposed_to_development_agent':True,
        'method':'Existing official choice evaluator, same four fixed corpora and E5 retrieval; only v3 LoRA strategy repeated.',
        'source_blocks_argument':'Existing evaluator passes retrieved hits only; this is not an API full-source-scope evaluation.',
        **source_metadata(source/'rag_evaluate.py'),
        'driver_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'groups':groups,'totals':totals,'historical_20261124_totals':original['totals'],
        'baseline_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=baseline,text=True).strip(),
        'paired_transitions':dict(transitions),'paired_before':dict(before_totals),'paired_after':dict(after_totals),
        'paired_same_retrieved_contexts':True,'individual_cases_not_printed_or_saved':True,
        'other_runtime_differences':other_runtime_differences,
        'answer_scope_groups':answer_scope_groups,
        'answer_scope_totals':{key:sum(group[key] for group in answer_scope_groups) for key in ('n','correct_including_review_refs','negative_review_ref_difference')},
        'answer_scope_note':'Historical strict score remains unchanged. This additional metric distinguishes an empty verified answer with review refs from a false citation.',
        'elapsed_seconds':round(perf_counter()-started,3),'completed':True}
output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'completed':True,'totals':totals,'paired_transitions':dict(transitions)}),flush=True)
