"""Check clause navigation on new fictional documents with the real local extractor."""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import torch
from fastapi.testclient import TestClient

from api import create_app
from manage import create_user
from ml import save
from store import configure, metadata, transaction


CASES = [
    ("number-reverse", ["제3조 (정산) 발주자는 2031-06-22까지 장비 구입비를 지급한다.",
        "제7조 (소형 장비) 제3조에도 불구하고 반송된 장비는 지급 대상에서 제외한다."], [2], False),
    ("number-forward", ["제1조 (반납) 설치자는 2032-10-12까지 시험기를 반환한다. 제4조의2를 적용한다.",
        "제4조의2 (검증)", "인수증이 접수된 경우에만 시험기를 인도한다."], [3], False),
    ("number-both", ["제6조 (운송) 운영사는 2034-11-23까지 완제품을 출고한다. 제8조에 따른다.",
        "제8조 (보관) 승인서가 확인된 경우에만 출고한다.",
        "제9조 (외부 창고) 제6조에도 불구하고 위험 표지가 있는 제품은 출고에서 제외한다."], [2, 3], False),
    ("title-brackets", ["제4조 (배송) 구매자는 2035-02-17까지 배송 주소를 전달한다. 「주소 변경」에 따른다.",
        "【주소 변경】", "확인 전화가 성립되면 신규 주소를 적용한다."], [3], False),
    ("title-reverse", ["제2조（택배 정산） 회계팀은 2036-04-15까지 운임을 지급한다.",
        "제6조 (해상) ‘택배 정산’에도 불구하고 해상 운임은 계약에 포함하지 않는 예외다."], [2], False),
    ("title-plain", ["제2조 (발주) 공급자는 2037-07-16까지 플라스틱 원판을 납품한다. ‘반품 조정’에서 규정한 경우를 따른다.",
        "제7조. 반품 조정", "구매자 과실이 확인된 경우에는 반품 의무에서 제외한다."], [3], False),
    ("title-duplicate", ["제2조 (납품) 공급자는 2038-05-04까지 걸쇠를 납품한다. ‘납품 보류’를 적용한다.",
        "제5조 (납품 보류) 기계가 고장난 경우에만 보류한다.",
        "제6조 (납품 보류) 관세가 미납된 경우에만 보류한다."], [], True),
    ("number-duplicate", ["제1조 (지급) 구매자는 2039-08-09까지 이용료를 지급한다. 제8조를 적용한다.",
        "제8조 (인수) 인수증이 확인된 경우에만 적용한다.",
        "제8조 (통지) 별도의 지정 업체는 적용에서 제외한다."], [], False),
    ("same-topic-no-reference", ["제2조 (지급) 구매자는 2040-02-29까지 정산금을 지급한다.",
        "제5조 (정산 예외) 비정기 정산금은 별도 보고가 필요한 예외다."], [], False),
    ("literal-mention", ["제1조 (상환) 구매자는 2041-01-02까지 보증금을 반환한다. ‘상환 보류’라는 표현을 문서에 넣는다.",
        "【상환 보류】", "연기 통지가 접수된 경우에만 적용한다."], [], False),
    ("article-prefix", ["제3조 (조달) 발주자는 2042-10-18까지 원고를 전달한다.",
        "제9조 (범위) 제13조에도 불구하고 밝은 종이는 대상에서 제외한다."], [], False),
    ("preserved-named-heading", ["제1조 (공급) 공급사는 2043-09-22까지 모형을 납품한다. ‘납품 제한’에 정한 기준을 따른다.",
        "제6조 (납품 제한)", "수령 확인이 완료되면 납품할 수 있다. 다만 제한 대상은 제외한다."], [3], False),
]

INDEPENDENT_CASES = [
    ("invoice", ["제11조 (청구) 대리점은 2044-01-17까지 보험료 청구서를 교부한다.",
        "제16조 (특칙) 제11조에도 불구하고 환급 거래는 발급 대상에서 제외한다."], [2], False),
    ("fixture", ["제21조 (수거) 직원은 2045-02-22까지 시험 치구를 수거한다. 제26조의3에 따른다.",
        "제26조의3 (안전)", "운반 구역 통제가 완료되면 수거할 수 있다."], [3], False),
    ("badge", ["제31조 (출입) 경비원은 2046-03-15까지 방문증 번호를 보낸다. ‘임시 출입’에 따라 처리한다.",
        "【임시 출입】", "방문 시간표가 확인된 경우에만 번호를 보낸다."], [3], False),
    ("notification", ["제41조 (장애 보고) 지점장은 2047-04-12까지 장애 현황을 등록한다.",
        "제49조 (장기 점검) 「장애 보고」에도 불구하고 계획된 점검은 이 등록에서 제외한다."], [2], False),
    ("duplicate-label", ["제51조 (인수) 업체는 2048-05-14까지 인수 확인서를 발급한다. ‘확인 지연’을 참조한다.",
        "제57조 (확인 지연) 입회자가 없을 때에는 검수를 미룬다.",
        "제58조 (확인 지연) 전산 오류가 확인된 경우에만 날짜를 늦춘다."], [], True),
    ("duplicate-number", ["제61조 (교환) 대리인은 2049-06-20까지 절연판을 교환한다. 제67조를 따른다.",
        "제67조 (부속품) 파손이 확인된 경우에만 교환한다.",
        "제67조 (검사) 외형 검사에서 제외한다."], [], False),
    ("unrelated-deposit", ["제71조 (임대 보증) 임차인은 2050-07-23까지 계약 보증금을 납부한다.",
        "제79조 (입찰 보증) 공개 입찰에는 별도 보증금 납부 예외가 있다."], [], False),
    ("defined-string", ["제81조 (회수) 감독자는 2051-08-28까지 잠금 장치를 회수한다. 보고서에는 ‘장치 보류’라는 말을 쓴다.",
        "〔장치 보류〕", "승강기가 멈춘 경우에만 회수를 연기한다."], [], False),
    ("forward-korean-width", ["제91조（납기 확인） 납품자는 2052-09-05까지 자재 표찰을 확인한다. 「표찰 재등록」에서 규정한 사항을 따른다.",
        "제96조: 표찰 재등록", "분실 신고가 접수되면 예외로 재등록한다."], [3], False),
    ("dual-alias", ["제101조 (확인서 전송) 지원팀은 2053-10-22까지 확인서를 송부한다. ‘연장 통지’를 적용한다.",
        "제103조 (연장 통지) 신청서 원본이 확인된 경우에는 송부를 보류한다.",
        "제109조 (별도 통지) 제101조에도 불구하고 군용 우편은 대상에서 제외한다."], [2, 3], False),
]


def inspect_case(client, case):
    label, lines, expected, ambiguity = case
    raw = "\n".join(lines).encode()
    upload = client.post("/api/contracts", data={"info": json.dumps({"title": "가상 " + label})},
                         files={"file": ("fiction.txt", raw)})
    upload.raise_for_status()
    contract, version = upload.json().values()
    route = f"/api/versions/{version}"
    started = time.perf_counter()
    analysis = client.post(route + "/analyze", json={})
    elapsed = round(time.perf_counter() - started, 3)
    detail = client.get(f"/api/contracts/{contract}").json()["versions"][0]
    anchored = [item for item in detail["obligations"] if item["data"].get("source") == "model"
                and any(ref["id"] == 1 for ref in item["data"]["refs"])]
    anchored_matches = [
        sorted({entry["id"] for entry in item["clause_candidates"]}
               | ({ref["id"] for ref in item["data"]["refs"]} & set(expected))) == expected
        for item in anchored
    ]
    manual = client.post(route + "/obligations", json={"action": "합성 원문 검토",
                         "refs": [{"id": 1, "quote": lines[0]}]})
    manual.raise_for_status()
    latest = client.get(f"/api/contracts/{contract}").json()["versions"][0]
    draft = next(item for item in latest["obligations"] if item["id"] == manual.json()["id"])
    observed = [entry["id"] for entry in draft["clause_candidates"]]
    observed_ambiguity = any("제목 중복" in reason for reason in draft["qualifier_reasons"])
    return {"case": label, "document_sha256": hashlib.sha256(raw).hexdigest(),
            "expected": expected, "observed": observed, "expected_title_ambiguity": ambiguity,
            "observed_title_ambiguity": observed_ambiguity, "analysis_http": analysis.status_code,
            "model_anchored_candidates": len(anchored), "model_anchored_any_link_match": any(anchored_matches),
            "analysis_seconds": elapsed}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--embed-model", required=True)
    parser.add_argument("--device", default="cpu", choices=("cpu", "cuda"))
    parser.add_argument("--suite", default="development", choices=("development", "independent"))
    parser.add_argument("--output", required=True)
    config = parser.parse_args()
    torch.set_num_threads(4)
    os.environ.update(AI_LOCAL_MODEL=config.model, AI_LOCAL_ADAPTER=config.adapter,
                      AI_LOCAL_EMBED_MODEL=config.embed_model, AI_LOCAL_DEVICE=config.device,
                      AI_EXTRACTION_MODE="spans", AI_ALLOW_OPENAI="0")
    with TemporaryDirectory() as directory:
        folder = Path(directory).as_posix()
        os.environ.update(AI_CHECKPOINT_PATH=folder + "/graph.sqlite", AI_INDEX_PATH=folder + "/qdrant")
        engine = configure(f"sqlite:///{folder}/app.sqlite")
        try:
            metadata.create_all(engine)
            with transaction(engine) as connection:
                create_user(connection, "fiction", "synthetic-test-password", "reviewer")
            with TestClient(create_app(engine)) as client:
                login = client.post("/api/login", json={"name": "fiction", "password": "synthetic-test-password"})
                login.raise_for_status()
                client.headers["Authorization"] = "Bearer " + login.json()["token"]
                cases = INDEPENDENT_CASES if config.suite == "independent" else CASES
                results = [inspect_case(client, case) for case in cases]
        finally:
            engine.dispose()
    report = {
        "synthetic": True, "suite": config.suite, "device": config.device, "model": Path(config.model).name,
        "adapter": Path(config.adapter).name, "embedding": Path(config.embed_model).name,
        "cases": results, "case_count": len(results),
        "manual_link_correct": sum(item["expected"] == item["observed"]
                                   and item["expected_title_ambiguity"] == item["observed_title_ambiguity"]
                                   for item in results),
        "model_with_anchor": sum(item["model_anchored_candidates"] > 0 for item in results),
        "model_with_any_anchored_link_match": sum(item["model_anchored_any_link_match"] for item in results),
    }
    save(config.output, report)
    print(json.dumps({key: value for key, value in report.items() if key != "cases"}, ensure_ascii=False))
    if report["manual_link_correct"] != report["case_count"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
