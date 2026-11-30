"""Predeclared stated aggregates/return amounts; no implicit calculation oracle in the product."""


def particle(word, with_final, without_final):
    return with_final if (ord(word[-1]) - ord("가")) % 28 else without_final


def cases(suite):
    if suite == "development":
        actor, outsider = "수탁자", "발주자"
        fields, kinds, qualifier = ("보증금", "대금"), ("반환액", "총액", "합계", "차액"), "기존"
        first, second = 120000, 45000
    elif suite == "confirmation":
        actor, outsider = "공급자", "임차인"
        fields, kinds, qualifier = ("수수료", "임대료"), ("환급액", "총액", "합계", "차액"), "조정"
        first, second = 230000, 67000
    else:
        raise ValueError(suite)
    rows = []
    for index, field in enumerate(fields):
        other = fields[(index + 1) % len(fields)]
        joined_field = field + particle(field,"과","와")
        other_object = other + particle(other,"을","를")
        base = f"{actor}의 {field}{particle(field,'은','는')} {first:,}원이다."

        def add(name, source, query, expected=""):
            rows.append({"name":field+"_"+name,"source":source,"question":query,"expected_quote":expected,
                         "expected_ref_ids":[1] if expected else [],"required_review_ids":[]})

        for kind in kinds:
            value = first-second if kind == "차액" else first+second
            topic = kind + particle(kind,"은","는")
            source = f"{actor}의 {field} {topic} {value:,}원이다."
            query = f"{actor}의 {field} {topic} 얼마인가요?"
            add(kind+"_stated",source,query,source)
            together = f"{actor}의 {joined_field} {other}의 {topic} {value:,}원이다."
            add(kind+"_stated_topics",together,f"{actor}의 {joined_field} {other}의 {topic} 얼마인가요?",together)
            qualified = source.replace(kind,qualifier+" "+kind)
            add(kind+"_qualified",qualified,query.replace(kind,qualifier+" "+kind),qualified)
            if kind in ("반환액","환급액"):
                alias = source.replace(kind,kind[:-1]+" 금액")
                add(kind+"_alias",alias,query.replace(kind,kind[:-1]+"금액"),alias)
            elif kind == "합계":
                explicit = f"{actor}의 {joined_field} {other_object} 더한 합계는 {value:,}원이다."
                add(kind+"_operation_stated",explicit,f"{actor}의 {joined_field} {other_object} 더하면 얼마인가요?",explicit)
            elif kind == "차액":
                explicit = f"{actor}의 {field}에서 {other_object} 차감한 차액은 {value:,}원이다."
                add(kind+"_operation_stated",explicit,f"{actor}의 {field}에서 {other_object} 빼면 얼마인가요?",explicit)
            else:
                explicit = (f"{actor}의 {field}{particle(field,'은','는')} {first:,}원이며 "
                            f"{other}{particle(other,'은','는')} {second:,}원이고 총액은 {value:,}원이다.")
                add(kind+"_components_and_total",explicit,f"{actor}의 {joined_field} {other}의 총액은 얼마인가요?",explicit)
            add(kind+"_base_not_answer",base,query)
            components = (f"{actor}의 {field}{particle(field,'은','는')} {first:,}원이며 "
                          f"{other}{particle(other,'은','는')} {second:,}원이다.")
            add(kind+"_not_computed",components,f"{actor}의 {joined_field} {other}의 {topic} 얼마인가요?")
            wrong = "총액" if kind != "총액" else kinds[0]
            add(kind+"_wrong_kind",source.replace(kind,wrong),query)
            add(kind+"_wrong_owner",source.replace(actor,outsider),query)
        for kind in ("총액","합계"):
            stated = f"{actor}의 {kind}{particle(kind,'은','는')} {first+second:,}원이다."
            query = f"{actor}의 {kind}{particle(kind,'은','는')} 얼마인가요?"
            add(kind+"_generic_stated",stated,query,stated)
            add(kind+"_generic_not_base",base,query)
    return rows
