"""Predeclared monetary qualifier/contrast cases; same-author related templates."""


def particle(word, with_final, without_final):
    return with_final if (ord(word[-1]) - ord("가")) % 28 else without_final


def cases(suite):
    if suite == "development":
        actor, fields = "위탁자", ("보증금", "수리비")
        qualifiers, first, second = ("추가", "잔여", "기존"), "183,000원", "296,000원"
    elif suite == "confirmation":
        actor, fields = "매수인", ("위약금", "수수료")
        qualifiers, first, second = ("최종", "기본", "조정"), "314,000원", "427,000원"
    else:
        raise ValueError(suite)
    rows = []
    for index, field in enumerate(fields):
        topic = field + particle(field, "은", "는")
        other = fields[(index + 1) % len(fields)]
        other_topic = other + particle(other, "은", "는")
        base = f"{actor}의 {topic} {first}이다."

        def add(name, source, query, expected="", ids=None):
            rows.append({"name": f"{field}_{name}", "source": source, "question": query,
                         "expected_quote": expected, "expected_ref_ids": ids or ([1] if expected else []),
                         "required_review_ids": []})

        for q_index, qualifier in enumerate(qualifiers):
            alternate = qualifiers[(q_index + 1) % len(qualifiers)]
            source = f"{actor}의 {qualifier} {topic} {second}이다."
            other_qualified = f"{actor}의 {alternate} {topic} {first}이다."
            query = f"{actor}의 {qualifier} {topic} 얼마인가요?"
            add(qualifier+"_literal", source, query, source)
            joined = source.replace(qualifier+" ", qualifier)
            add(qualifier+"_spacing", joined, query, joined)
            add(qualifier+"_base_distractor", base+"\n"+source, query, source, [2])
            add(qualifier+"_other_qualifier_distractor", source+"\n"+other_qualified, query, source)
            add(qualifier+"_base_is_not_qualified", base, query)
            add(qualifier+"_qualified_is_not_base", source, f"{actor}의 {topic} 얼마인가요?")
            add(qualifier+"_different_qualifier", other_qualified, query)
            add(qualifier+"_unpriced", f"{actor}의 {qualifier} {topic} 별도로 정하며 {other_topic} {first}이다.", query)
            add(qualifier+"_unqualified_multiple_scopes", base+"\n"+source, f"{actor}의 {topic} 얼마인가요?")
        add("contrast_word", base, f"{actor}의 {other} 말고 {topic} 얼마인가요?", base)
        add("contrast_negated", base, f"{actor}의 {other}{particle(other,'이','가')} 아닌 {topic} 얼마인가요?", base)
        add("contrast_missing_target", base.replace(field,other), f"{actor}의 {other} 말고 {topic} 얼마인가요?")
        add("multiple_fields_still_require_both", base, f"{actor}의 {other}와 {topic} 얼마인가요?")
    return rows
