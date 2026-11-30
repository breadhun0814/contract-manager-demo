"""Predeclared monetary question wording and property binding, related synthetic templates."""


def cases(suite):
    if suite=="development":
        owner,field,other="구매자","보증금","수리비"
        value="152,000원"
        requests=("금액 좀 알려줘","금액을 정확히 알려주세요","금액만 알려줘","금액","얼만가요?","얼만지 알려줘")
    elif suite=="confirmation":
        owner,field,other="위탁자","대금","임대료"
        value="263,000원"
        requests=("액수 좀 알려주세요","금액을 말해주세요","금액만 보여줘","액수","얼만가요?","얼만지 확인해줘")
    else:
        raise ValueError(suite)
    rows=[]
    topic=field+("은" if (ord(field[-1])-ord("가"))%28 else "는")
    raw=f"{owner}의 {topic} {value}이다."
    no_value=f"{owner}는 2293-04-17까지 {field}을 납부한다."

    def add(name,source,query,expected=""):
        rows.append({"name":name,"source":source,"question":query,"expected_quote":expected,
                     "expected_ref_ids":[1] if expected else [],"required_review_ids":[]})

    for index,request in enumerate(requests):
        query=f"{owner}의 {field} {request}"
        add(f"request_{index}_priced",raw,query,raw)
        add(f"request_{index}_unpriced",no_value,query)
    for index,property in enumerate(("금액","액수","가격")):
        source=f"{owner}의 {field} {property}{'은' if (ord(property[-1])-ord('가'))%28 else '는'} {value}이다."
        query=f"{owner}의 {field} 금액은 얼마인가요?"
        add(f"property_{index}_stated",source,query,source)
        joined=source.replace(field+" "+property,field+property)
        add(f"property_{index}_joined",joined,query,joined)
        add(f"property_{index}_not_other_fee",source.replace(field,other),query)
    add("explicit_source_inspection",no_value,f"{field} 금액 관련 원문",no_value)
    add("quantity_keeps_its_kind",f"{owner}의 납품 수량은 30개이다.",f"{owner}의 납품 수량은 얼만가요?",f"{owner}의 납품 수량은 30개이다.")
    add("generic_multiple_fees",raw+f"\n{owner}의 {other}는 74,000원이다.",f"{owner}의 금액 좀 알려줘")
    return rows
