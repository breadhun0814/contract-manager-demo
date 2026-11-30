"""Predeclared explicit unit questions; no exchange-rate or tax calculation."""

UNITS = (("원", "KRW"), ("달러", "USD"), ("유로", "EUR"),
         ("엔", "JPY"), ("위안", "CNY"), ("파운드", "GBP"))


def cases(suite):
    if suite == "development":
        owner, field, number, indices = "구매자", "보증금", "372,000", range(3)
    elif suite == "confirmation":
        owner, field, number, indices = "위탁자", "수수료", "483,000", range(3, 6)
    else:
        raise ValueError(suite)
    rows = []
    for index in indices:
        word, code = UNITS[index]
        other_word, other_code = UNITS[(index + 1) % len(UNITS)]
        raw = f"{owner}의 {field}는 {number} {code}이다."

        def add(name, question, source=raw, expected=""):
            rows.append({"name": code + "_" + name, "source": source, "question": question,
                         "expected_quote": expected, "expected_ref_ids": [1] if expected else [],
                         "required_review_ids": []})

        add("word_request", f"{owner}의 {field}는 몇 {word}인가요?", expected=raw)
        add("code_request", f"{owner}의 {field}는 {code}로 얼마인가요?", expected=raw)
        add("unspecified_unit", f"{owner}의 {field}는 얼마인가요?", expected=raw)
        add("different_unit", f"{owner}의 {field}는 몇 {other_word}인가요?")
        add("conversion_not_stated", f"{owner}의 {field}는 {other_code}로 얼마인가요?")
        add("rate_not_absolute", f"{owner}의 {field}는 몇 {word}인가요?",
            source=f"{owner}의 {field}는 기준금액의 7%로 정한다.")
    return rows
