"""Count relation shapes for positive single-actor mismatches without exposing protected rows."""
import argparse
from collections import Counter
import importlib
import json
from pathlib import Path
import re
import sys

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source-root',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()
if args.output.exists():parser.error('새 출력 경로를 지정하세요.')
sys.path.insert(0,str(args.source_root.resolve()))
from evidence import explicit_actors
from rag_evaluate import materialize
groups=[]
for suite in ('guard','roles','calendar','parties'):
    fixture=importlib.import_module('rag_'+suite+'_holdout')
    counts=Counter()
    for row,blocks,gold,ids in materialize(fixture.CASES,fixture.DISTRACTORS):
        if not ids:continue
        actors=explicit_actors(row['question'],question=True)
        if len(actors)!=1:continue
        for block in blocks:
            if block['id'] not in ids:continue
            subjects=explicit_actors(block['text'])
            if len(subjects)!=1 or subjects==actors:continue
            counts['single_actor_mismatch']+=1
            requested=next(iter(actors));stated=next(iter(subjects))
            text=re.sub(r'\s+|[“”‘’\"\'「」『』]','',block['text'])
            doc=re.sub(r'\s+|[“”‘’\"\'「」『』]','', ''.join(b['text'] for b in blocks))
            counts['requested_actor_in_gold_source_'+str(requested in text)]+=1
            counts['requested_actor_is_recipient_'+str(bool(re.search(re.escape(requested)+r'(?:에게|한테|께)',text)))]+=1
            counts['query_receiving_action_'+str(bool(re.search(r'받는|받을|수령|인수',row['question'])))]+=1
            counts['query_receiving_action_broad_'+str(bool(re.search(r'받|수신|도착|확보|수령|인수',row['question'])))]+=1
            counts['requested_actor_in_full_document_'+str(requested in doc)]+=1
            declaration=any(re.search(re.escape(left)+r'[:：=]'+re.escape(right),doc)
                            or re.search(re.escape(left)+r'(?:을|를)'+re.escape(right)+r'(?:이라|라)(?:한다|칭한다|부른다)',doc)
                            for left,right in ((requested,stated),(stated,requested)))
            counts['explicit_role_declaration_'+str(bool(declaration))]+=1
            apposition=any(re.search(re.escape(left)+r'[（(](?:이하)?'+re.escape(right)+r'[）)]',doc)
                           or re.search(re.escape(left)+r'(?:은|는)'+re.escape(right)+r'이다',doc)
                           for left,right in ((requested,stated),(stated,requested)))
            counts['explicit_alias_apposition_'+str(bool(apposition))]+=1
    groups.append({'suite':suite,'counts':dict(counts)})
report={'synthetic':True,'individual_cases_printed_or_saved':False,'purpose':'Aggregate relation-shape diagnosis, no row text or IDs',
        'groups':groups}
args.output.parent.mkdir(parents=True,exist_ok=True)
with args.output.open('x',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
print(json.dumps(report))
