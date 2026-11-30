"""Condition-focused development cases. Independent holdout is loaded only for evaluation."""
from ml_corpus import clause, development, split_rows
from ml_corpus_v3 import additional_development, authored as base_case

DATASET_VERSION = "ko-2026-11-v4"


def authored(split, family, i, blocks, labels, **options):
    result = base_case(split, "v4-" + family, i, blocks, labels, **options)
    result["origin"] = DATASET_VERSION
    result["contract"] = f"{DATASET_VERSION}/{family}/{i:02d}"
    return result


def conditional_development():
    people = ("가상 검증팀","가상 원가정산과","가상 회수사","가상 장부관리자","가상 장비지원실",
              "가상 물류대리인","가상 발송처","가상 준수위원회","가상 계량팀","가상 설명자료부")
    required = ("점검 사진을 인계한다","검정 결과를 송달한다","입고 파일을 등록한다","기한 목록을 갱신한다",
                "추가 출고표를 제출한다","포장 상태를 비교한다","안전 내역을 봉인한다","공동 보증서를 대조한다",
                "인증키 송달부를 정정한다","잔액 목록을 폐기한다")
    topics = ("이관 신청","검사 취소","단가 신고","복구 완료","반려 사유 확인",
              "교체 확인","공급량 대조","회수 연락","디지털 도장 승인","진행 여부 확인")
    out = []
    for i in range(20):
        actor, action, subject = people[i%10], required[i*3%10], topics[i*7%10]
        due = f"{2050+i//12}-{i%12+1:02d}-{i%19+7:02d}까지"
        wait = f"{i%7+2}달력일 이내"
        prefix = f"{subject} 통지가 도착한 경우에만"
        late = f"{subject} 결과가 확인된 때에 한한다"
        jointly = f"{subject} 문서가 진본이고 담당 부서가 승인한 경우"
        negative = f"{subject} 요청이 철회되지 않은 경우"
        qualifier = f"서면으로 {subject} 책임을 인정받았을 때"
        early = f"{prefix} {actor} 담당자가 {due} {action}."
        tail = f"{actor}는 {wait} {action}. 이 조치는 {late}."
        complex_ = f"{jointly}, {actor}의 대응 의무로 {action}. 마감은 {due}."
        except_ = f"{actor}은 {negative} {wait} {action}."
        prior = f"의무자가 {actor}이며 {action}."
        supplementary = f"위 조항은 {qualifier} 적용된다. 사용 기한은 {wait}로 둔다."
        reference = clause(actor, action, quote=prior)
        reference.update(condition=qualifier, deadline_text=wait)
        reference["refs"].append({"id":2,"quote":supplementary})
        unsettled = f"{actor}는 {prefix} {action}. 날짜는 양측이 만나 따로 정한다."
        option = f"{prefix} {actor}의 처리 여부는 재량에 따른다. 일정을 {due} 할 수도 있다."
        metadata = f"내부 교육 자료의 목차는 {subject} 절차, 관련 부서 및 처리 시점을 설명한다."
        examples = [
            ("prefix-only",[early],[clause(actor,action,due,prefix,quote=early)]),
            ("tail-condition",[tail],[clause(actor,action,wait,late,quote=tail)]),
            ("and-trigger",[complex_],[clause(actor,action,due,jointly,quote=complex_)]),
            ("nonwithdrawal",[except_],[clause(actor,action,wait,negative,quote=except_)]),
            ("sectioned-gate",[prior,supplementary],[reference]),
            ("future-negotiation",[unsettled],[clause(actor,action,"양측이 만나 따로 정한다",prefix,quote=unsettled)]),
            ("optional-condition",[option],[]),
            ("descriptive-index",[metadata],[]),
        ]
        out.extend(authored("train",key,i,blocks,labels,defer=bool(labels)) for key,blocks,labels in examples)
    for i,(actor,obj) in enumerate(zip(
        ("가상 운전소","가상 회사포털관리실","가상 방문예약국","가상 정밀감정반","가상 창고보안실","가상 창업검증처"),
        ("배송 범위","보안 교육","장비 회송","일지 정오표","봉인 테이프","수령 확인서"),
    )):
        action = f"{obj} 변경 근거를 제출한다"
        guard = f"{obj} 변경이 확정되지 않으면"
        event = f"{obj} 증빙 접수 후에"
        date = f"2061-{i+1:02d}-{i+20:02d}"
        first = f"{actor} 측의 별도 준수사항은 {action}. {guard} 이행되지 않으며, 최종 시한은 {date}이다."
        next_ = f"별지에 기재된 {actor}의 임무. {event} {action}. 제출 전 시점은 5영업일 이내로 한다."
        reference = f"해당 파일은 {obj} 예시본으로 보완을 권유할 수 있으나 통지할 의무는 없다."
        checks = [
            ("condition-negative-when",first,[clause(actor,action,date,guard,quote=first)]),
            ("separator-event",next_,[clause(actor,action,"5영업일 이내",event,quote=next_)]),
            ("learning-example",reference,[]),
        ]
        out.extend(authored("validation",key,i,[text],labels,defer=bool(labels)) for key,text,labels in checks)
    return out


def parts(include_test=True):
    rows = development() + additional_development() + conditional_development()
    if include_test:
        from ml_holdout_v4 import holdout
        rows += holdout(authored, clause)
    return split_rows(rows)

