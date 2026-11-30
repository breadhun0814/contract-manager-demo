"""Independent synthetic holdout. Do not use these clauses in training or prompt development."""

def holdout(case, clause):
    rows = []
    def add(family, blocks, labels, question, **fields):
        rows.append(case("test", "held-" + family, len(rows), blocks, labels, query=question, **fields))

    body = "반송의 최종 시한은 2036-02-29이다. 반송 기한을 지킬 책임이 있는 이용사는 하자 부품을 회수한다."
    add("asset-return", [body], [clause("이용사", "하자 부품을 회수한다", "2036-02-29", quote=body)],
        "하자 부품 회수의 최종 시한은?", rule={"kind":"fixed","date":"2036-02-29"},due=["2036-02-29"])
    body = "입금이 취소된 경우에만 중개업체가 수수료 잔액을 환급한다. 통보 받은 즉시 처리한다."
    add("reversal", [body], [clause("중개업체","수수료 잔액을 환급한다","통보 받은 즉시","입금이 취소된 경우에만",quote=body)],
        "입금 취소 시 수수료 환급은 언제 이루어져야 하나?", defer=True)
    body = "유효한 식별표에 일련번호를 인쇄하는 일은 작업반 소관이며 정기 교체일은 2037-08-22이다."
    add("serial-print", [body], [clause("작업반","일련번호를 인쇄하는 일","2037-08-22",quote=body)],
        "식별표 일련번호 인쇄의 교체일은?", rule={"kind":"fixed","date":"2037-08-22"},due=["2037-08-22"])
    body = "이행 역할표 | 현장 정보 제공 | 재난안내팀 | 마감 2040-10-05"
    add("matrix", [body], [clause("재난안내팀","현장 정보 제공","2040-10-05",quote=body)],
        "역할표의 현장 정보 제공은 몇 월 며칠까지인가?", rule={"kind":"fixed","date":"2040-10-05"},due=["2040-10-05"])
    body = "잔고 확인표를 누가 전달할지는 담당자 지정 회의에서 정한다. 전달 시점은 추후 협의."
    add("delegation", [body], [], "이 조항에 이미 확정된 전달 시한이 있나?")
    body = "내부 직원 전용 통계표에는 지점별 평균값이 집계된다."
    add("status-statistics", [body], [], "통계표에 이행 날짜가 정해져 있는가?")
    first = "제18항에 따라 교육대행사가 장비 급송을 지시한다."
    second = "제18항의 급송 지시 시한은 행사일 전날까지이다."
    item = clause("교육대행사","장비 급송을 지시한다",quote=first)
    item["deadline_text"] = "행사일 전날까지"
    item["refs"].append({"id":2,"quote":second})
    add("cross-reference", [first,second], [item], "교육대행사의 급송 지시 시한은?", defer=True)
    body = "재직 확인 업무는 보안사무국이 수행할 수 있는 항목의 예에 불과하다."
    add("permission-examples", [body], [], "보안사무국에 재직 확인을 강제하는 기한이 있는가?")
    body = "이전 기산일이 지나면 센서 검사부에서 부적합 스티커를 부착한다. 최종 시점은 2042-03-03 정오."
    add("sensor-control", [body], [clause("센서 검사부","부적합 스티커를 부착한다","2042-03-03 정오","이전 기산일이 지나면",quote=body)],
        "부적합 스티커 부착의 최종 시점은?", defer=True)
    first = "설치확인서는 교통지원실이 무조건 배포한다. 배포 기한 2038-03-21."
    second = "사용 중단 안내는 장비관리팀이 고지한다. 고지 기한 2039-06-01."
    add("mixed-responsibility", [first,second], [clause("교통지원실","배포한다", "2038-03-21",quote=first),
        clause("장비관리팀","고지한다","2039-06-01",evidence_id=2,quote=second)], "설치확인서 배포 기한은?")
    body = "접수 창구의 업무 시간은 매일 9시부터 18시까지이다. 이 표는 안내 정보이다."
    add("hours-only", [body], [], "접수 창구 안내에 서류 납부의 확정 기한이 있는가?")
    body = "설계사가 장애 발생일 다음 날부터 3영업일 이내에 복구 계획을 발송한다. 휴일 조정은 없다."
    add("incident-remediation", [body], [clause("설계사","복구 계획을 발송한다","3영업일 이내","장애 발생일",quote=body)],
        "복구 계획을 보내는 기간은?", rule={"kind":"relative","event":"장애","days":3,
        "unit":"business","inclusive":False,"adjust":"none"},defer=True)
    body = "고객지원센터에 참고용 발신 주소를 공유해도 된다. 연락이 필요한지는 각 당사자가 판단한다."
    add("optional-contact", [body], [], "발신 주소 공유 완료일이 의무로 정해졌나?")
    body = "주관사는 전자 증표를 출력한다. 기한을 특정할 수 없어 서면으로 일정을 합의한다."
    add("open-calendar", [body], [clause("주관사","전자 증표를 출력한다","서면으로 일정을 합의",quote=body)],
        "전자 증표를 출력하는 시점이 정해졌나?", defer=True)
    body = "청소업체가 외장 유리를 세척한다. 첫 세척일 2040-01-31, 이후 매월 말일, 총 두 차례."
    add("seasonal-first", [body], [clause("청소업체","외장 유리를 세척한다","첫 세척일 2040-01-31, 이후 매월 말일",quote=body)],
        "외장 유리 세척은 언제부터 반복되는가?", rule={"kind":"monthly","start":"2040-01-31","count":2,"short_month":"last"},
        due=["2040-01-31","2040-02-29"])
    return rows

