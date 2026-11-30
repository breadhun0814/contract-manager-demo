"""Fresh, predeclared date-function and company-subject cases.

Both suites are same-author structural families, not independent accuracy data.
No existing final evaluation fixture is used here.
"""


def subject(name):
    last = ord(name[-1]) - ord("가")
    return name + ("은" if 0 <= last <= 11171 and last % 28 else "는")


def cases(suite):
    if suite == "development":
        noun, event, due = "계측 일람표", "2142-03-11", "2142-04-23"
        modifiers = ("작성한", "발급받은", "수령한", "검토한")
        companies = (("햇살회사", "들녘회사"), ("주식회사 한빛정밀", "주식회사 달무리정밀"),
                     ("유한회사 은빛기술", "유한회사 단풍기술"), ("청솔연구소", "잣나무연구소"))
    elif suite == "confirmation":
        noun, event, due = "재고 대조표", "2151-07-13", "2151-08-24"
        modifiers = ("접수된", "서명한", "개정된", "완료한")
        companies = (("여울회사", "물결회사"), ("주식회사 고운공업", "주식회사 버들공업"),
                     ("유한회사 아침산업", "유한회사 새벽산업"), ("Northway회사", "Southway회사"))
    else:
        raise ValueError(suite)
    rows = []
    def add(name, source, expected="", actor="구매자"):
        rows.append({"name": name, "source": source,
                     "question": f"{actor}의 {noun} 제출 기한은?",
                     "expected_quote": expected, "expected_ref_ids": [1] if expected else [],
                     "required_review_ids": []})
    for modifier in modifiers:
        add("event_and_due_" + modifier, f"구매자는 {event}에 {modifier} {noun}를 {due}까지 제출한다.", due + "까지")
        add("event_only_" + modifier, f"구매자는 {event}에 {modifier} {noun}를 제출한다.")
        add("event_cutoff_and_due_" + modifier, f"구매자는 {event}까지 {modifier} {noun}를 {due}까지 제출한다.", due + "까지")
        # An actual submission day must not be discarded as a document creation day.
        add("actual_due_" + modifier, f"구매자는 {due}에 {noun}를 제출한다.", due)
    for document in ("공문", "계약서", "통지서", "보고서"):
        add("dated_document_and_due_" + document,
            f"구매자는 {event}자 {document}에 따라 {due}까지 {noun}를 제출한다.", due + "까지")
        add("dated_document_only_" + document,
            f"구매자는 {noun} 제출 기한을 안내한 {event}자 {document}{'을' if document == '공문' else '를'} 보관한다.")
    for actor, other in companies:
        add("company_own_date_" + actor,
            f"{subject(actor)} {due}까지 {noun}를 제출한다.\n{subject(other)} {event}까지 {noun}를 제출한다.", due + "까지", actor)
        add("company_wrong_subject_" + actor,
            f"{subject(other)} {due}까지 {noun}를 제출한다.", actor=actor)
        add("company_direct_" + actor,
            f"{subject(actor)} {due}까지 {noun}를 제출한다.", due + "까지", actor)
        add("company_related_exception_" + actor,
            f"{subject(actor)} {due}까지 {noun}를 제출한다.\n다만 폐쇄된 경우 {subject(actor)} {noun}를 제출하지 않는다.", actor=actor)
    return rows
