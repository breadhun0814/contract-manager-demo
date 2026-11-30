"""Predeclared currency-token and clipped-value cases, not independent evaluation."""


def cases(suite):
    if suite == "development":
        owner, fields = "발주자", ("보증금", "수리비")
        valid = ("₩12,500", "￦12,500", "$12.50", "€12.50", "USD 12.50", "12.50 USD",
                 "12,500원", "−12,500원", "+12,500원", "금 일만이천오백원")
        invalid = ("₩12,50", "₩12,500,00", "$12.50.75", "€12ABC", "USD 12,50", "12,50 USD",
                   "12,500원본", "−12,50원", "￦12IDENT", "+12,500원칙")
    elif suite == "confirmation":
        owner, fields = "수급인", ("위약금", "임대료")
        valid = ("₩26,700", "￦26,700", "$26.70", "€26.70", "USD 26.70", "26.70 USD",
                 "26,700원", "−26,700원", "+26,700원", "금 이만육천칠백원")
        invalid = ("₩26,70", "₩26,700,00", "$26.70.95", "€26XYZ", "USD 26,70", "26,70 USD",
                   "26,700원본", "−26,70원", "￦26LABEL", "+26,700원칙")
    else:
        raise ValueError(suite)
    rows = []
    for field in fields:
        particle = "은" if (ord(field[-1]) - ord("가")) % 28 else "는"
        prefix = f"{owner}의 {field}{particle} "
        query = f"{owner}의 {field}{particle} 얼마인가요?"

        def add(name, source, expected=""):
            rows.append({"name": f"{field}_{name}", "source": source, "question": query,
                         "expected_quote": expected, "expected_ref_ids": [1] if expected else [],
                         "required_review_ids": []})

        for index, value in enumerate(valid):
            source = prefix + value + "이다."
            add(f"valid_{index}", source, source)
        for index, value in enumerate(invalid):
            add(f"invalid_{index}", prefix + value + "이다.")
        for value in ("₩" + "7" * 20, "USD " + "8" * 20):
            padding = ("대조기록 " * 90)[:347 - len(prefix)] + " "
            source = padding + prefix + value + "이다."
            add("clipped_" + value[:1], source)
    return rows
