"""Reproduce the new synthetic confirmation-vs-submission question through the actual local API."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():parser.error('기존 결과를 보존하도록 새 출력 경로를 지정하세요.')
    for key in ('AI_LOCAL_MODEL','AI_LOCAL_ADAPTER','AI_LOCAL_EMBED_MODEL'):
        if not os.environ.get(key):parser.error(key+' 로컬 경로를 설정하세요.')
    source_root=args.source_root.resolve();sys.path.insert(0,str(source_root))
    import torch
    from tests.restore_rehearsal import open_workspace
    from tests.runtime_metadata import source_metadata
    torch.set_num_threads(4)
    os.environ.update(AI_ALLOW_OPENAI='0',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    question='구매자의 보고서 확인 기한을 알려주시겠어요?'
    raw='구매자는 2355-02-19까지 보고서를 제출한다.'
    scratch=source_root/'runs/other-action-rehearsal';scratch.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='synthetic-',dir=scratch) as directory:
        folder=Path(directory)
        with open_workspace(folder,os.environ['AI_LOCAL_MODEL'],initialize=True) as client:
            upload=client.post('/api/contracts',data={'info':json.dumps({'title':'합성 다른 행위 반례'})},files={'file':('synthetic.txt',raw.encode())})
            upload.raise_for_status();version=upload.json()['version']
            response=client.post(f'/api/versions/{version}/ask',json={'text':question});response.raise_for_status();body=response.json()
    report={'synthetic_development_only':True,'protected_final_case':False,'actual_local_qwen_e5':True,
            'transport':'FastAPI TestClient, not network/browser','source':raw,'question':question,
            'expected_verified_answer':False,'actual_verified_answer':body.get('verified_answer'),
            'actual_answer':body.get('answer'),'passed':body.get('verified_answer') is False,
            'temporary_stores_removed':not folder.exists(),'harness_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            **source_metadata(__file__)}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
    print(json.dumps({'passed':report['passed'],'actual_verified_answer':report['actual_verified_answer'],'output':str(args.output)}))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
