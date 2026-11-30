"""Predeclared literal contract/billing amount names, not tax calculation or legal evaluation."""


def cases(suite):
    if suite=="development":
        owner,value,deposit="구매자","652,000원","73,000원"
        qualifier=""
    elif suite=="confirmation":
        owner,value,deposit="위탁자","763,000원","84,000원"
        qualifier="최종 "
    else:
        raise ValueError(suite)
    rows=[]
    labels=("계약금액","계약총액","공급가액","부가세액")
    for index,label in enumerate(labels):
        target=qualifier+label
        topic=target+('은' if (ord(target[-1])-ord('가'))%28 else '는')
        raw=f"{owner}의 {topic} {value}이다."
        query=f"{owner}의 {topic} 얼마인가요?"

        def add(name,source,expected="",question=None):
            rows.append({"name":label+"_"+name,"source":source,"question":question or query,
                         "expected_quote":expected,"expected_ref_ids":[1] if expected else [],"required_review_ids":[]})

        add("literal",raw,raw)
        combined=f"{owner}의 계약금은 {deposit}이며 {topic} {value}이다."
        add("separate_deposit",combined,combined)
        add("deposit_not_total",f"{owner}의 계약금은 {deposit}이다.")
        wrong=qualifier+labels[(index+1)%len(labels)]
        add("different_named_kind",raw.replace(target,wrong))
    return rows
