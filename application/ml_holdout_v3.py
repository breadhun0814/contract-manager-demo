"""Independent authored holdout for the diversified deadline extraction corpus."""


def holdout(case, clause):
    rows = []
    def add(family, blocks, labels, **fields):
        rows.append(case("test", family, len(rows), blocks, labels, **fields))

    body = "공제 증빙의 법정 시한을 이 약정에서는 2063-03-22로 정한다. 세금 환급반이 제휴 확인서를 송달한다."
    add("refund-proof", [body], [clause("세금 환급반","제휴 확인서를 송달한다","2063-03-22",quote=body)],
        rule={"kind":"fixed","date":"2063-03-22"},due=["2063-03-22"])
    body = "계수기 교정표를 정비조장이 작성한다. 검정 기관에서 확인을 받은 뒤 4달력일 안에 끝내야 한다."
    add("calibration-chart",[body],[clause("정비조장","작성한다","4달력일 안에","검정 기관에서 확인을 받은 뒤",quote=body)],defer=True)
    body = "재검 결과가 없으면 가상 예방교육실이 2062-01-26까지 중복 교육을 중단한다."
    add("duplicated-training",[body],[clause("가상 예방교육실","중복 교육을 중단한다","2062-01-26까지","재검 결과가 없으면",quote=body)],defer=True)
    one = "장비 수령인 필요 경비 정산 책임: 보급담당실이 차액 내역을 대조한다."
    two = "차액 내역 대조는 다음 회의 종료 시점까지 완료한다."
    item = clause("보급담당실","차액 내역을 대조한다",quote=one)
    item.update(deadline_text="다음 회의 종료 시점까지")
    item["refs"].append({"id":2,"quote":two})
    add("meeting-cross-reference",[one,two],[item],defer=True)
    body = "확인서는 회사가 정한 선택 예제이므로 해당 양식을 대신 쓸 수도 있다."
    add("form-example",[body],[])
    body = "우편 목록 기준표의 기한은 가상 운송처가 2066년 12월 9일 정오까지 노선 분류를 정정하는 것으로 한다."
    add("noon-amendment",[body],[clause("가상 운송처","노선 분류를 정정하는","2066년 12월 9일 정오까지",quote=body)],defer=True)
    one = "공동권리 계약에서는 검사항목을 종종 새로 고를 수 있다."
    two = "업무 대조표에서 신규 스캔 첨부는 전자납부팀이 2061-11-10까지 완료할 책임이 있다."
    add("second-paragraph",[one,two],[clause("전자납부팀","신규 스캔 첨부","2061-11-10까지",evidence_id=2,quote=two)])
    body = "게시물 수선에 필요한 자금의 기준서는 내부 참고에만 쓰이고 제출하지 않아도 된다."
    add("nonbinding-budget",[body],[])
    body = "인수증 수정일 2062-09-10과 목록 묶음 만료일 2062-10-02 중, 목록을 묶는 책임은 서류접수실에 있다."
    add("distractor-date",[body],[clause("서류접수실","목록을 묶는","2062-10-02",quote=body)])
    body = "서약서 취합 시 승인 부서 확인 직후 전송한다. 주체는 약정에서 정하지 않았다."
    add("unknown-owner",[body],[clause("","전송한다","확인 직후","서약서 취합 시",quote=body)],defer=True)
    body = "반납 대장 롤백을 맡는 데이터 수탁자는 2064-01-31 첫 수정 후 월말마다 3회 대장을 재작성한다."
    add("registry-recurrence",[body],[clause("데이터 수탁자","대장을 재작성한다","2064-01-31 첫 수정 후 월말마다 3회",quote=body)],
        rule={"kind":"monthly","start":"2064-01-31","count":3,"short_month":"last"},
        due=["2064-01-31","2064-02-29","2064-03-31"])
    body = "퇴실 관련 사내 안내 시간은 오전 7시부터 오후 11시까지다. 전자 이행 신호는 별도 약정에서 다룬다."
    add("opening-hours",[body],[])
    body = "검수 기록이 오기 전에는 검사부가 청산 신청을 반려하며, 반려 기한은 통지가 전달된 바로 그날이다."
    add("acceptance-exception",[body],[clause("검사부","청산 신청을 반려하며","통지가 전달된 바로 그날","검수 기록이 오기 전에는",quote=body)],defer=True)
    one = "가상 고객안심팀은 2067-04-09까지 명찰을 소각한다."
    two = "물류사업실 담당자는 업무 종료 후 안내서를 기록한다. 공통 자료에는 두 번째 일정이 명시되지 않았다."
    add("two-duty-one-date",[one,two],[clause("가상 고객안심팀","명찰을 소각한다","2067-04-09까지",quote=one),
        clause("물류사업실 담당자","안내서를 기록한다","업무 종료 후",evidence_id=2,quote=two)],defer=True)
    body = "업무 확인 전표 | 검증처: 결산운영실 | 작업: 이체 명세 회수 | 사내 교환 마감: 2067-08-04"
    add("directive-table",[body],[clause("결산운영실","이체 명세 회수","2067-08-04",quote=body)])
    body = "가상 설비 반려소에 문의할 경우 응답 예시 시점이 2068-01-01이고 의무 회신 한도는 따로 두지 않는다."
    add("example-answer",[body],[])
    body = "자료가 파기 요청 대상일 때에는 보안기록실에서 보호화 처리 로그를 봉인한다. 당사자 협의로 작업 날짜를 정한다."
    add("unfixed-security-record",[body],[clause("보안기록실","보호화 처리 로그를 봉인한다","당사자 협의","자료가 파기 요청 대상일 때에는",quote=body)],defer=True)
    body = "한가위 전에라는 표현의 의미는 추후 합의한다. 가상 검사센터의 대금 유예 자격 판단은 이 약정에서 다루지 않는다."
    add("concept-explanation",[body],[])
    body = "제77조. 기획확인자가 2069-06-07 17:45 UTC까지 면책 설명서를 보내야 한다."
    add("utc-exact",[body],[clause("기획확인자","면책 설명서를 보내야 한다","2069-06-07 17:45 UTC까지",quote=body)],
        rule={"kind":"fixed","date":"2069-06-07"},due=["2069-06-07"])
    body = "후속 조직화실에서 반출 수량의 목록을 다시 정리한다. 취합 접수를 기준으로 3영업일 이내에 처리한다."
    add("listed-business-day",[body],[clause("후속 조직화실","반출 수량의 목록을 다시 정리한다","3영업일 이내에","취합 접수를 기준으로",quote=body)],defer=True)
    return rows

