"""Additional synthetic clause families for deadline extraction development."""
from ml_corpus import case, clause, development, split_rows

DATASET_VERSION = "ko-2026-11-v3"


def authored(split, family, i, blocks, labels, **options):
    row = case(split, "v3-" + family, i, blocks, labels, **options)
    row["origin"] = DATASET_VERSION
    row["contract"] = f"{DATASET_VERSION}/{family}/{i:02d}"
    return row


def additional_development():
    roles = ("가상 검사실", "가상 주문팀", "가상 운영반", "가상 납품실", "가상 검토과",
             "가상 지원팀", "가상 기록소", "가상 관리센터")
    tasks = ("시험 증거를 보관한다", "규격표를 게시한다", "납부 전표를 전송한다", "보존 증서를 인계한다",
             "상태 명세를 갱신한다", "모의 도면을 제출한다", "지급 목록을 대조한다", "준비물 표지를 변경한다")
    events = ("통지 접수", "장비 확인", "기록 완료", "별표 송부", "적재 보고", "경고 인지", "파손 검토", "재작업 요청")
    extra = []
    for i in range(20):
        role, action, event = roles[i % 8], tasks[(i*3) % 8], events[(i*5) % 8]
        month, day = i % 12 + 1, i % 19 + 8
        iso = f"{2048+i//12}-{month:02d}-{day:02d}"
        clock = f"{2040+i//12}년 {month}월 {day}일 오후 {i%6+2}시 {10+i%6*5}분"
        days = f"{i%7+2}영업일 이내"
        a = f"마감일 {iso}. 이 날짜에 확인할 대상으로는 {role}에서 맡아 {action}."
        b1 = f"제{i+10}항 이행 주체인 {role}은 {action}."
        b2 = f"위 조항의 기산점은 {event}이다. 상대일수는 {days}로 한다."
        cross = clause(role, action, quote=b1)
        cross.update(condition=event, deadline_text=days)
        cross["refs"].append({"id":2,"quote":b2})
        c = f"{role} 지정. 증빙 원본이 들어오면 즉시 {action}."
        d = f"최종 시각은 {clock}까지이다. 마감 책임자는 {role}이고, 해당 담당자가 {action}."
        table = f"업무 기준표 │ 담당 {role} │ {action} │ 기한 {iso}"
        optional = f"{role}에서는 필요할 때 참고용으로 {tasks[i%8][:-2]}할 수 있다. 배포에 관한 강제 조건은 없다."
        history = f"약정 작성일은 {iso}. 별도 마감 규정 없이 {role}이(가) {action}."
        absent = f"담당을 아직 지정하지 않았다. 어느 부서에서든 {iso}까지 {action}."
        month_due = f"매월 {i % 19 + 9}일까지"
        recurring = f"정기 이행 구분 아래의 {role} 책임: {month_due} {action}."
        cases = [
            ("header-date-before-verb",[a],[clause(role,action,iso,quote=a)],False),
            ("separate-anchor",[b1,b2],[cross],True),
            ("after-party-trigger",[c],[clause(role,action,"즉시","증빙 원본이 들어오면",quote=c)],True),
            ("hour-minute-before-role",[d],[clause(role,action,clock+"까지",quote=d)],False),
            ("matrix-row",[table],[clause(role,action,iso,quote=table)],False),
            ("nonbinding-option",[optional],[],False),
            ("historical-date",[history],[clause(role,action,quote=history)],True),
            ("unassigned-party",[absent],[clause("",action,iso+"까지",quote=absent)],True),
            ("recurrences-with-day",[recurring],[clause(role,action,month_due,quote=recurring)],False),
        ]
        extra.extend(authored("train",family,i,blocks,labels,defer=defer) for family,blocks,labels,defer in cases)
    for i, (role, action, thing) in enumerate(zip(
            ("가상 건물회계실","가상 연수팀","가상 감독반","가상 외부이관소","가상 연대사무실","가상 이행위원회"),
            ("관리 수량을 증명한다","설명 영상을 게시한다","폐수 성상을 기록한다","소모 자재를 인도한다","재구성 목록을 평가한다","협조 확인서를 수신한다"),
            ("원가 입증서","설명 요청","산출 사례","유지 확인","안건 번호","기호표"))):
        date = f"2058-{i+1:02d}-{i+10:02d}"
        temporal = f"절대 시한의 효력은 {date} 종료 시에 발생하며, 대상 이행은 {role}에서 {action}."
        when = f"{thing}가 재발송되는 경우"
        dependent = f"지정 역할이 명확한 {role}이 {action}. {when}에는 완료 통지 직후에 처리한다."
        monthly = f"반복 항목은 {action}. 처리 주기는 분기 최종 근무일까지이며 수행부서는 {role}이다."
        example = f"실제 서식이 아니라 예시 화면이다. {thing} 관련 기입 숫자는 올해 평가의 참고자료다."
        values = [
            ("effect-at-end",temporal,[clause(role,action,date,quote=temporal)]),
            ("conditional-after-duty",dependent,[clause(role,action,"완료 통지 직후",when,quote=dependent)]),
            ("quarterly-tail-role",monthly,[clause(role,action,"분기 최종 근무일까지",quote=monthly)]),
            ("illustrative-worksheet",example,[]),
        ]
        extra.extend(authored("validation",family,i,[text],gold) for family,text,gold in values)
    return extra


def parts(include_test=True):
    rows = development() + additional_development()
    if include_test:
        from ml_holdout_v3 import holdout
        rows += holdout(authored, clause)
    return split_rows(rows)

