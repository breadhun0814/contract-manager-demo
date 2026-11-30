"""Versioned synthetic benchmark with deterministic train and validation generators."""
from collections import defaultdict
from difflib import SequenceMatcher
import re

DATASET_VERSION = "ko-2026-11-v2"

def clause(party, action, deadline="", condition="", evidence_id=1, quote=None):
    if quote is None:
        raise ValueError("정답을 뒷받침하는 원문이 필요합니다.")
    return {"party": party, "action": action, "condition": condition, "deadline_text": deadline,
            "refs": [{"id": evidence_id, "quote": quote}]}

def case(split, family, index, blocks, labels, *, query=None, rule=None, due=(), defer=False):
    source = [{"id": i, "text": text} for i, text in enumerate(blocks, 1)]
    for item in labels:
        quotes = []
        for ref in item["refs"]:
            if ref["quote"] not in source[ref["id"] - 1]["text"]:
                raise ValueError("합성 정답과 원문 근거가 일치하지 않습니다.")
            quotes.append(ref["quote"])
        for value in (item["party"], item["action"], item["condition"], item["deadline_text"]):
            if value and not any(value in quote for quote in quotes):
                raise ValueError("합성 레이블이 원문 범위를 벗어났습니다.")
    return {"synthetic": True, "origin": DATASET_VERSION, "split": split, "family": family,
            "contract": f"{DATASET_VERSION}/{family}/{index:02d}", "blocks": source, "gold": labels,
            "query": query, "rule": rule or {"kind": "unknown"}, "due": list(due), "defer": defer}

ACTORS = ("가상 자문사", "가상 운영자", "가상 연구팀", "가상 공급사", "가상 유통사", "가상 점검기관")
ACTIONS = ("검사표를 발행한다", "예치금을 적립한다", "자산 내역을 전송한다", "계측 증명서를 전달한다",
           "백업 로그를 보관한다", "출고 도면을 공유한다", "정산 명세를 작성한다", "허가서를 갱신한다")
CONDITIONS = ("승인 통지가 도착하면", "검사가 취소되면", "접수가 승인되면", "변경 주문이 수리되면",
              "검수 거절이 확인되면", "입고 증빙이 접수되면")
OBJECTS = ("거래 장부", "등록표", "표준 자재 목록", "관리 대상 설비", "승인 신청서", "기술 안내서")

def development():
    rows = []
    for i in range(20):
        actor, action = ACTORS[i % len(ACTORS)], ACTIONS[(i * 3) % len(ACTIONS)]
        condition = CONDITIONS[(i * 5) % len(CONDITIONS)]
        target = OBJECTS[(i * 5) % len(OBJECTS)]
        day = f"{2034 + i // 12}-{i % 12 + 1:02d}-{i % 19 + 7:02d}"
        deadline = day + "까지"
        fixed = f"이행 담당: {actor}. 해당 담당자는 {deadline} {action}."
        whole = f"{condition} {actor}(은)는 접수일로부터 {i % 8 + 2}일 이내 {action}."
        trigger = f"접수일로부터 {i % 8 + 2}일 이내"
        descriptive = f"별표에 기재된 {target}은(는) 이 거래의 참고에 사용될 수 있다."
        permission = f"{actor}에 조언을 구할 수 있으나 {target}의 이용 여부는 각자 정할 수 있다."
        repeat = f"{actor} 담당: 매월 마지막 영업일까지 {action}."
        other = ACTORS[(i + 2) % len(ACTORS)]
        split1 = f"{actor}(은)는 정해진 기한 없이 {action}."
        split2 = f"{other}(은)는 같은 날까지 정정 요구를 접수한다."
        data = [
            ("date-keyed", [fixed], [clause(actor, action, deadline, quote=fixed)]),
            ("trigger-first", [whole], [clause(actor, action, trigger, condition, quote=whole)]),
            ("monthly-direct", [repeat], [clause(actor, action, "매월 마지막 영업일까지", quote=repeat)]),
            ("two-roles", [split1, split2], [clause(actor, action, "정해진 기한 없이", quote=split1),
                                            clause(other, "정정 요구를 접수한다", "같은 날까지", evidence_id=2, quote=split2)]),
            ("definition", [descriptive], []),
            ("discretion", [permission], []),
        ]
        rows.extend(case("train", family, i, blocks, labels) for family, blocks, labels in data)
    for i in range(6):
        actor = ("가상 조사자", "가상 기록실", "가상 설계처", "가상 경비업체", "가상 전산실", "가상 안전업체")[i]
        object_ = ("요약 문서", "복구 결과", "재설계 내역", "현장 일지", "작업 현황", "보호구 명세")[i]
        action = f"{object_}를 인계한다"
        deadline = f"2039년 {i + 3}월 {i + 11}일 오전"
        sentence = f"인계 처리 시점은 {deadline}으로 하고, {actor} 측에서 {action}."
        uncertain = f"계약 종료 시 {actor}에서 위임 철회서를 제출한다. 제출일은 별도 협의한다."
        context = f"보관되는 {object_}의 유형은 사업장에 게시된 양식으로 분류한다."
        values = [
            ("inverted-date", sentence, [clause(actor,action,deadline,quote=sentence)]),
            ("termination-negotiated", uncertain, [clause(actor,"위임 철회서를 제출한다","별도 협의","계약 종료 시",quote=uncertain)]),
            ("classification-policy", context, []),
        ]
        rows.extend(case("validation", family, i, [text], labels) for family, text, labels in values)
    return rows

def evaluation():
    from ml_holdout import holdout
    return holdout(case, clause)

def split_rows(rows):
    result = defaultdict(list)
    groups = {}
    normalized = [re.sub(r"[\W\d]+", "", " ".join(block["text"] for block in row["blocks"])) for row in rows]
    for i, row in enumerate(rows):
        split = row["split"]
        if groups.setdefault(row["family"], split) != split:
            raise ValueError("분할 사이에 조항 유형이 중복됩니다.")
        for j, prior in enumerate(rows[:i]):
            if prior["split"] == split:
                continue
            longer = max(len(normalized[i]), len(normalized[j]))
            if longer and 2 * min(len(normalized[i]),len(normalized[j])) / (len(normalized[i])+len(normalized[j])) < .85:
                continue
            if SequenceMatcher(None, normalized[i], normalized[j]).ratio() >= .85:
                raise ValueError("분할 간 유사도 기준 초과: " + row["contract"])
        result[split].append(row)
    return result

def parts(include_test=True):
    return split_rows(development() + (evaluation() if include_test else []))

