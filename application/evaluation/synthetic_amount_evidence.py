"""Predeclared fresh amount-question evidence cases, same-author template families.

No fixed final fixture was inspected to create these cases. These are not an
independent real-contract or financial-calculation accuracy evaluation.
"""


def particle(word, with_final, without_final):
    return with_final if (ord(word[-1]) - ord("가")) % 28 else without_final


def cases(suite):
    if suite == "development":
        actor, due = "구매자", "2242-04-17"
        fields = ("대금", "보증금", "수리비", "위약금")
        value, written = "350,000원", "금 삼십만원"
        variants = ("₩125,000이다", "250 USD이다", "기준금액의 5%로 정한다", "−25,000원이다")
    elif suite == "confirmation":
        actor, due = "위탁자", "2251-07-19"
        fields = ("임대료", "수수료", "사용료", "연체료")
        value, written = "470,000원", "금 사십만원"
        variants = ("₩236,000이다", "430 USD이다", "기준금액의 7%로 정한다", "−39,000원이다")
    else:
        raise ValueError(suite)
    rows = []
    def add(name, source, field, expected="", ids=None):
        rows.append({"name": name, "source": source,
                     "question": f"{actor}의 {field}{particle(field, '은', '는')} 얼마인가요?",
                     "expected_quote": expected, "expected_ref_ids": ids or ([1] if expected else []),
                     "required_review_ids": []})
    for index, field in enumerate(fields):
        prefix = f"{actor}의 {field}{particle(field, '은', '는')} "
        actual = prefix + value + "이다."
        date_only = f"{actor}{particle(actor, '은', '는')} {due}까지 {field}{particle(field, '을', '를')} 납부한다."
        add(field + "_actual", actual, field, actual)
        add(field + "_date_distractor", date_only + "\n" + actual, field, actual, [2])
        spelled = prefix + written + "이다."
        add(field + "_written", spelled, field, spelled)
        variant = prefix + variants[index] + "."
        add(field + "_variant", variant, field, variant)
        add(field + "_date_only", date_only, field)
        other = fields[(index + 1) % len(fields)]
        add(field + "_other_entity", f"{actor}의 {other}{particle(other, '은', '는')} {value}이다.", field)
        add(field + "_unit_homonym", f"{actor}의 {field} 검토 문서 번호는 「1000원본」이다.", field)
        add(field + "_no_value", prefix + "원 단위로 표시하며 액수는 별도로 정하지 않는다.", field)
    return rows
