"""Predeclared financial-reference and adjustment cases; same-author related templates."""


def particle(word, with_final, without_final):
    return with_final if (ord(word[-1]) - ord("가")) % 28 else without_final


def cases(suite):
    if suite=="development":
        owner,other="구매자","공급자"
        fields=("보증금","대금")
        first,second="246,000원","357,000원"
        title="정산 조정"
    elif suite=="confirmation":
        owner,other="위탁자","수탁자"
        fields=("수수료","임대료")
        first,second="468,000원","579,000원"
        title="금액 특칙"
    else:
        raise ValueError(suite)
    rows=[]
    for index,field in enumerate(fields):
        other_field=fields[(index+1)%len(fields)]
        topic=field+particle(field,"은","는")
        raw=f"{owner}의 {topic} {first}이다."
        query=f"{owner}의 {topic} 얼마인가요?"

        def add(name,source,expected="",review=()):
            rows.append({"name":field+"_"+name,"source":source,"question":query,"expected_quote":expected,
                         "expected_ref_ids":[1] if expected else [],"required_review_ids":list(review)})

        article="제3조 (정산) "+raw+" 제8조를 적용한다."
        add("article_condition",article+"\n제8조 (특칙) 검사에 불합격한 경우 위 금액을 감액한다.",review=(1,2))
        named="제3조 (정산) "+raw+f" 「{title}」에 따른다."
        add("title_condition",named+f"\n제8조 ({title}) 검사에 불합격한 경우 위 금액을 감액한다.",review=(1,2))
        add("ambiguous_title",named+f"\n제8조 ({title}) 폐업한 경우 위 금액을 감액한다.\n제9조 ({title}) 정전인 경우 위 금액을 감액한다.",review=(1,2,3))
        add("adjacent_reference",raw+"\n다만 검사에 불합격한 경우 위 금액을 감액한다.",review=(1,2))
        add("changed_reference",raw+f"\n위 금액은 {second}으로 변경한다.",review=(1,2))
        add("relative_percent",f"{owner}{particle(owner,'은','는')} {field}{particle(field,'을','를')} 10% 감액한다.")
        add("relative_currency",f"{owner}{particle(owner,'은','는')} {field}{particle(field,'을','를')} {second} 감액한다.")
        add("reference_after_blank_note",raw+"\n금액 근거 문단의 원본을 보존한다.\n다만 검사에 불합격한 경우 위 금액을 감액한다.",review=(1,3))
        add("plain",raw,raw)
        add("duplicate_reference",raw+f"\n위 금액은 {first}이다.",raw)
        separate=(f"{owner}의 {other_field}{particle(other_field,'은','는')} {second}이다.")
        add("reference_targets_other_fee",raw+"\n"+separate+"\n다만 검사에 불합격한 경우 위 금액을 감액한다.",raw)
        separate_party=raw.replace(owner,other)
        add("reference_targets_other_party",raw+"\n"+separate_party+"\n다만 검사에 불합격한 경우 위 금액을 감액한다.",raw)
        add("unreferenced_other_article","제3조 (정산) "+raw+"\n제8조 (배송) 검사에 불합격한 경우 위 금액을 감액한다.","제3조 (정산) "+raw)
        add("literal_title_is_not_reference",raw+f" 문서 분류에는 「{title}」라는 이름을 쓴다.\n제8조 ({title}) 검사에 불합격한 경우 위 금액을 감액한다.",raw)
        add("explicit_destination",f"{owner}의 {topic} {second}으로 감액한다.",f"{owner}의 {topic} {second}으로 감액한다.")
        add("different_field_condition",raw+f"\n다만 검사에 불합격한 경우 {owner}의 {other_field} 납부 의무는 면제된다.",raw)
    return rows
