"""Predeclared lexical distractor cases; related templates, not independent evaluation."""


def cases(suite):
    if suite == "development":
        owner, other = "주식회사 흰솔상사", "주식회사 가온법인"
        fields = ("보증금", "수수료", "위약금")
        amount = "213,000원"
    elif suite == "confirmation":
        owner, other = "유한회사 별빛물류", "유한회사 다온기술"
        fields = ("임대료", "사용료", "계약금")
        amount = "327,000원"
    else:
        raise ValueError(suite)
    compact = owner.replace(" ", "")
    rows = []
    for field in fields:
        particle = "은" if (ord(field[-1]) - ord("가")) % 28 else "는"
        actual = f"{owner}의 {field}{particle} {amount}이다."
        question = f"{compact}의 {field} 금액은 얼마인가요?"
        for size, position in ((8, 7), (24, 12), (64, 63), (160, 80), (400, 399)):
            lines = [f"{compact}의 {field} 금액은 문서 구분 항목이며 분류 번호는 R{n:04d}이다." for n in range(size - 1)]
            lines.insert(position, actual)
            rows.append({"name": f"{field}_{size}_position_{position + 1}", "source": "\n".join(lines),
                         "question": question, "expected_quote": actual, "expected_ref_ids": [position + 1],
                         "required_review_ids": []})
        notes = [f"{compact}의 {field} 금액은 문서 구분 항목이며 분류 번호는 N{n:04d}이다." for n in range(24)]
        for name, extra in (("unpriced", []), ("other_owner", [actual.replace(owner, other)]),
                            ("unbound_balance", [f"{owner}의 {field} 검토 문서에는 계좌 잔액 {amount}이 기록되어 있다."])):
            rows.append({"name": f"{field}_{name}", "source": "\n".join([*notes, *extra]),
                         "question": question, "expected_quote": "", "expected_ref_ids": [],
                         "required_review_ids": []})
    return rows
