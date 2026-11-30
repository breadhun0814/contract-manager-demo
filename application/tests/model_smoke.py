"""Exercise the API's actual local-model, Qdrant and LangGraph path with fictional text."""
import argparse
import json
import os
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import torch
from fastapi.testclient import TestClient

from api import create_app
from ai_routes import extraction_mode
from manage import create_user
from ml import save
from store import configure, metadata, transaction

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--adapter")
    parser.add_argument("--embed-model")
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    parser.add_argument("--spans", action="store_true")
    parser.add_argument("--output", default="evaluation/model-api.json")
    options = parser.parse_args()
    torch.set_num_threads(4)
    os.environ["AI_LOCAL_MODEL"] = options.model
    os.environ["AI_LOCAL_DEVICE"] = options.device
    if options.embed_model:
        os.environ["AI_LOCAL_EMBED_MODEL"] = options.embed_model
    if options.spans:
        os.environ["AI_EXTRACTION_MODE"] = "spans"
    if options.adapter:
        os.environ["AI_LOCAL_ADAPTER"] = options.adapter
    with TemporaryDirectory() as temp:
        root = Path(temp).as_posix()
        os.environ.update(AI_CHECKPOINT_PATH=root+"/graph.sqlite", AI_INDEX_PATH=root+"/qdrant")
        engine = configure(f"sqlite:///{root}/app.sqlite")
        metadata.create_all(engine)
        with transaction(engine) as connection:
            create_user(connection,"fiction","fiction-test-secret","reviewer")
        with ExitStack() as resources:
            resources.callback(engine.dispose)
            client = resources.enter_context(TestClient(create_app(engine)))
            login = client.post("/api/login",json={"name":"fiction","password":"fiction-test-secret"})
            headers = {"Authorization":"Bearer "+login.json()["token"]}
            upload = client.post("/api/contracts",headers=headers,
                data={"info":json.dumps({"title":"가상 CPU 모델 통합"})},
                files={"file":("fiction.txt","가상의 운영자는 2035-01-09까지 목록을 제출한다.".encode())})
            upload.raise_for_status()
            result = upload.json()
            path = f"/api/versions/{result['version']}"
            question = client.post(path+"/ask",headers=headers,json={"text":"목록 제출 날짜는?"})
            analysis = client.post(path+"/analyze",headers=headers,json={})
            detail = client.get(f"/api/contracts/{result['id']}",headers=headers).json()["versions"][0]
            review = None
            if analysis.status_code == 200 and detail["obligations"]:
                for item in detail["obligations"]:
                    corrected = {**item["data"], "party":"운영자", "action":"목록 제출", "condition":"",
                                 "rule":{"kind":"fixed","date":"2035-01-09"}, "revision":item["revision"],
                                 "reason":"합성 자료에서 주체, 제출 대상을 확인하고 날짜를 구조화함"}
                    edit = client.put(f"/api/obligations/{item['id']}",headers=headers,json=corrected)
                    edit.raise_for_status()
                    approval = client.post(f"/api/obligations/{item['id']}/review",headers=headers,json={
                        "revision":edit.json()["revision"],"state":"approved","note":"합성 자료 원문 대조"})
                    approval.raise_for_status()
                finished = client.post(path+"/finish-review",headers=headers)
                dates = [entry["date"] for entry in client.get("/api/agenda",headers=headers).json()]
                review = {"finish_status":finished.status_code, "body":finished.json(), "approved_dates":dates}
            report = {"model":options.model,"adapter":options.adapter,"synthetic":True,
                "embedding":options.embed_model,"device":options.device,"spans":extraction_mode()=="spans",
                "extraction_mode":extraction_mode(),
                "query":{"status":question.status_code,"body":question.json()},
                "analysis":{"status":analysis.status_code,"body":analysis.json(),"job":detail["job"],
                            "candidates":len(detail["obligations"]),
                            "candidate_fields":[item["data"] for item in detail["obligations"]], "review":review},
                "index_created":Path(root+"/qdrant/meta.json").is_file()}
            report["passed"] = bool(question.status_code == 200 and question.json().get("verified_answer")
                and question.json().get("answer") == "2035-01-09까지" and analysis.status_code == 200
                and review and review["finish_status"] == 200 and review["body"].get("state") == "finished"
                and "2035-01-09" in review["approved_dates"] and report["index_created"])
            save(options.output,report)
            print(json.dumps(report,ensure_ascii=False))
        if not report["passed"]:
            raise RuntimeError("실제 모델 API 검사가 실패했습니다. 저장한 검사 결과를 확인하세요.")

if __name__ == "__main__":
    main()

