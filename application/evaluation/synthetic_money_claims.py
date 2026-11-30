"""Predeclared same-author money-owner and field-binding development/confirmation.

These related template families are not independent contract accuracy evaluation.
Previously protected final fixtures were not inspected to construct these cases.
"""
def particle(word, with_final, without_final):
    return with_final if (ord(word[-1]) - ord("가")) % 28 else without_final


def cases(suite):
    if suite == "development":
        actor, other = "주식회사 노을상사", "유한회사 파도법인"
        fields = ("보증금", "위약금", "수수료")
        price, second = "680,000원", "920,000원"
    elif suite == "confirmation":
        actor, other = "유한회사 고운물류", "주식회사 새봄기술"
        fields = ("임대료", "사용료", "계약금")
        price, second = "740,000원", "980,000원"
    else:
        raise ValueError(suite)
    rows = []
    for index, field in enumerate(fields):
        another = fields[(index + 1) % len(fields)]
        subject = actor + particle(actor, "은", "는")
        other_subject = other + particle(other, "은", "는")
        topic = field + particle(field, "은", "는")
        another_topic = another + particle(another, "은", "는")
        literal = f"{actor}의 {topic} {price}이다."
        question = f"{actor}의 {topic} 얼마인가요?"

        def add(name, source, expected="", review=(), query=None):
            rows.append({"name": field + "_" + name, "source": source,
                         "question": query or question, "expected_quote": expected,
                         "expected_ref_ids": [1] if expected else [],
                         "required_review_ids": list(review)})

        add("owned", literal, literal)
        add("other_owner_value", literal + f"\n{other}의 {topic} {second}이다.", literal)
        add("other_owner_condition", literal + f"\n다만 폐업한 경우 {other}의 {field} 납부 의무는 면제된다.", literal)
        mixed = f"{actor}의 {topic} {price}이며 {another_topic} 별도로 정한다."
        add("different_field_unpriced", mixed, mixed)
        combined = f"{actor}의 {topic} {price}이며 {other}의 {topic} {second}이다."
        add("owners_inline", combined, combined)
        add("quoted_field_question", literal, literal, query=f"{actor}의 「{field}」 금액은 얼마인가요?")
        field_role = field + particle(field, "으로", "로")
        bound = f"{subject} {field_role} {price}을 납부한다."
        add("field_payment", bound, bound)
        reverse = f"{subject} {price}을 {field_role} 납부한다."
        add("reverse_payment", reverse, reverse)
        add("only_other_owner", f"{other}의 {topic} {price}이다.")
        add("account_balance", f"{actor}의 {field} 검토 문서에는 계좌 잔액 {price}이 기록되어 있다.")
        add("different_bound_fee", f"{actor}의 {topic} 별도로 정하며 {another_topic} {price}이다.")
        add("owner_missing", f"{topic} {price}이다.")
        add("joint_unallocated", f"{actor}와 {other}의 {topic} 합계 {price}이다.")
        add("owned_conflict", literal + f"\n{actor}의 {topic} {second}이다.", review=(1, 2))
        add("owned_condition", literal + f"\n다만 폐업한 경우 {actor}의 {field} 납부 의무는 면제된다.", review=(1, 2))
        add("recipient_is_not_asserted_owner", f"{other_subject} {actor}에게 {field} {price}을 납부한다.")
    return rows
