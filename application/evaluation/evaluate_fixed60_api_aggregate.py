"""Run protected fixed cases through authenticated in-process HTTP, aggregate output only."""
import argparse
from collections import Counter
from contextlib import closing
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--source-ref',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error('새 출력 경로를 지정하세요.')
    owning=Path(__file__).resolve().parents[1];root=args.source_root.resolve()
    commit=subprocess.check_output(['git','rev-parse',args.source_ref],cwd=owning,text=True).strip()
    names=('api.py','ai_routes.py','modeling.py','documents.py','ocr.py','ocr_reviews.py','store.py','manage.py',
           'clause_links.py','evidence.py','ml.py','deadlines.py','calendar_export.py','security.py','sqlite_snapshot.py')
    for name in names:
        expected=subprocess.check_output(['git','show',commit+':'+name],cwd=owning).replace(b'\r\n',b'\n')
        assert (root/name).read_bytes().replace(b'\r\n',b'\n')==expected,'runtime_source_mismatch'
    sys.path.insert(0,str(root))
    import torch
    from qdrant_client import QdrantClient
    from sqlalchemy import select
    from manage import purge
    from rag_evaluate import materialize
    from store import configure,transaction,versions
    from tests.restore_rehearsal import open_workspace
    torch.set_num_threads(4)
    os.environ.update(AI_ALLOW_OPENAI='0',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    totals=Counter();groups=[];started=perf_counter();scratch=owning/'runs/fixed-api-aggregate-workspaces'
    scratch.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='synthetic-',dir=scratch) as directory:
        folder=Path(directory);engine=configure('sqlite:///'+(folder/'database.sqlite').as_posix())
        try:
            with open_workspace(folder,os.environ['AI_LOCAL_MODEL'],initialize=True) as client:
                for suite in ('guard','roles','calendar','parties'):
                    fixture=importlib.import_module('rag_'+suite+'_holdout')
                    documents=list(materialize(fixture.CASES,fixture.DISTRACTORS));counts=Counter()
                    for row,blocks,gold,expected_ids in documents:
                        response=client.post('/api/contracts',data={'info':json.dumps({'title':'합성 보호 자료 집계 검사'})},
                                             files={'file':('synthetic.txt','\n'.join(b['text'] for b in blocks).encode())})
                        assert response.status_code==200,'upload_status_failure'
                        contract,version=response.json()['id'],response.json()['version']
                        with transaction(engine) as connection:
                            stored=connection.execute(select(versions.c.blocks).where(versions.c.id==version)).scalar_one()
                        assert [(b['id'],b['text']) for b in stored]==[(b['id'],b['text']) for b in blocks],'fixture_parse_shape_mismatch'
                        response=client.post(f'/api/versions/{version}/ask',json={'text':row['question']})
                        assert response.status_code==200,'ask_status_failure'
                        result=response.json();verified=bool(result.get('verified_answer'))
                        quote=result['answer'] if verified else '';refs=result.get('refs',[])
                        found=[r['id'] for r in refs];positive=bool(expected_ids)
                        valid=not verified or any(quote in r['text'] for r in refs)
                        correct=(quote==gold and found==expected_ids and verified and valid) if positive else not verified
                        counts.update(n=1,positive_n=int(positive),negative_n=int(not positive),correct=int(correct),
                                      correct_citations=int(positive and correct),unnecessary_abstentions=int(positive and not verified),
                                      wrong_positive_citations=int(positive and verified and not correct),false_citations=int(not positive and verified),
                                      invalid_source_quotes=int(not valid),unverified_with_refs=int(not verified and bool(refs)),
                                      parsed_text_and_ids_preserved=1)
                        with transaction(engine) as connection:purge(connection,contract,str(contract))
                    groups.append({'suite':suite,'metrics':dict(counts),'corpus_sha256':hashlib.sha256(json.dumps(documents,sort_keys=True,ensure_ascii=False).encode()).hexdigest()})
                    totals.update(counts)
                    print(json.dumps({'suite':suite,'metrics':dict(counts)}),flush=True)
                assert client.get('/api/contracts').json()==[],'contracts_not_cleaned'
                with closing(QdrantClient(path=str(folder/'qdrant'))) as index:
                    assert index.get_collections().collections==[],'collections_not_cleaned'
        finally:engine.dispose()
    assert totals['n']==60 and totals['parsed_text_and_ids_preserved']==60,'incomplete_corpus'
    report={'synthetic':True,'actual_local_qwen_e5':True,'http_transport':'FastAPI TestClient in-process, not network or browser',
            'source_commit':commit,'runtime_files_sha256':{name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in names},
            'harness_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'individual_cases_printed_or_saved':False,'protected_cases_used_to_tune':False,
            'api_scoring':'Verified exact positive quote+IDs; negatives require verified_answer=false. UI review/fallback text is not scored as an answer. Not the legacy retrieved-only strict protocol.',
            'groups':groups,'totals':dict(totals),'remaining_contracts_collections':0,'temporary_stores_removed':not folder.exists(),
            'elapsed_seconds':round(perf_counter()-started,3),'completed':True}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
    print(json.dumps({'totals':dict(totals),'completed':True}),flush=True)


if __name__=='__main__':
    try:main()
    except Exception as error:
        # Never expose a protected request/response through an exception or traceback.
        print(json.dumps({'completed':False,'error_type':type(error).__name__,'details_redacted':True}),flush=True)
        raise SystemExit(1)
