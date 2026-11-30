"""Predeclared joint money/date questions, related templates not independent evaluation."""


def particle(word, with_final, without_final):
    return with_final if (ord(word[-1]) - ord("가")) % 28 else without_final


def cases(suite):
    if suite == "development":
        actor, other = "주식회사 여울상사", "유한회사 초록법인"
        fields, price, second = ("보증금", "대금"), "156,000원", "267,000원"
        due, revised, document = "2291-04-17", "2291-08-23", "2291-01-07"
    elif suite == "confirmation":
        actor, other = "유한회사 햇살기술", "주식회사 바른물류"
        fields, price, second = ("임대료", "사용료"), "378,000원", "489,000원"
        due, revised, document = "2297-05-19", "2297-09-25", "2297-02-09"
    else:
        raise ValueError(suite)
    rows = []
    for index, field in enumerate(fields):
        topic = field + particle(field, "은", "는")
        obj = field + particle(field, "을", "를")
        subject = actor + particle(actor, "은", "는")
        other_subject = other + particle(other, "은", "는")
        money = f"{actor}의 {topic} {price}이다."
        deadline = f"{subject} {due}까지 {obj} 납부한다."
        together = f"{actor}의 {topic} {price}이며 {subject} {due}까지 {obj} 납부한다."
        question = f"{actor}의 {field} 금액과 납부기한은?"

        def add(name, source, expected="", ids=None, query=None, review=()):
            rows.append({"name": field+"_"+name, "source": source, "question": query or question,
                         "expected_quote": expected, "expected_ref_ids": ids or ([1] if expected else []),
                         "required_review_ids": list(review)})

        add("same_sentence", together, together)
        add("when_how_much", together, together, query=f"{actor}의 {obj} 언제 얼마 납부하나요?")
        add("two_sentences_one_block", money+" "+deadline, money+" "+deadline)
        dated = f"{subject} {document}에 작성한 문서를 대조했고 "+together
        add("document_date", dated, dated)
        other_line = together.replace(actor,other).replace(price,second).replace(due,revised)
        add("other_party", together+"\n"+other_line, together)
        compact = actor.replace(" ","")
        notes = [f"{compact}의 {field} 금액과 납부기한은 분류 항목이며 문서 번호는 M{n:03d}이다." for n in range(8)]
        add("retrieval_omission", "\n".join([*notes,together]), together, [9], query=f"{compact}의 {field} 금액과 납부기한은?")
        signed = together.replace(price,"−"+price)
        add("signed_money", signed, signed)
        add("quoted_field", together, together, query=f"{actor}의 「{field}」 금액과 납부기한은?")
        add("date_only", deadline)
        add("money_only", money)
        another = fields[(index+1)%len(fields)]
        add("other_fee_money", f"{actor}의 {another}{particle(another,'은','는')} {price}이며 "+deadline)
        add("other_party_deadline", f"{actor}의 {topic} {price}이며 {other_subject} {due}까지 {obj} 납부한다.")
        add("other_party_money", f"{other}의 {topic} {price}이며 "+deadline)
        add("condition", together+f"\n다만 정전인 경우 {subject} {obj} 납부하지 않는다.", review=(1,2))
        add("money_conflict", together+f"\n{actor}의 {topic} {second}이다.", review=(1,2))
        add("date_conflict", together+"\n"+deadline.replace(due,revised), review=(1,2))
    return rows
