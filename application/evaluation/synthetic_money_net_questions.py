"""Predeclared arithmetic-scope questions: a named raw amount does not establish an adjusted amount."""


def cases(suite):
    if suite == 'development':
        owner, small, large, total, summed, delta = '구매자','100,000','200,000','600,000','300,000','100,000'
    elif suite == 'confirmation':
        owner, small, large, total, summed, delta = '임차인','140,000','260,000','740,000','400,000','120,000'
    else:
        raise ValueError(suite)
    base = f'{owner}의 보증금은 {small}원이며 {owner}의 수리비는 {large}원이며 '
    rows = []

    def add(name, question, kind, number=total, positive=False):
        topic = kind+('은' if (ord(kind[-1])-ord('가'))%28 else '는')
        raw = base+f'{owner}의 {topic} {number}원이다.'
        rows.append({'name':name,'source':raw,'question':f'{owner}의 '+question,
                     'expected_quote':raw if positive else '', 'expected_ref_ids':[1] if positive else [],
                     'required_review_ids':[]})

    add('literal_total','총액은 얼마인가요?','총액',positive=True)
    add('literal_refund','반환액은 얼마인가요?','반환액',positive=True)
    add('stated_sum','보증금과 수리비를 더한 합계는 얼마인가요?','합계',summed,True)
    add('stated_difference','수리비에서 보증금을 뺀 차액은 얼마인가요?','차액',delta,True)
    add('excluded_total','보증금을 제외한 총액은 얼마인가요?','총액')
    add('excluded_refund','수리비를 제외한 반환액은 얼마인가요?','반환액')
    add('subtracted_total','보증금을 뺀 총액은 얼마인가요?','총액')
    add('subtracted_refund','수리비를 차감한 반환액은 얼마인가요?','반환액')
    add('sum_named_contract','보증금과 수리비를 더한 계약금액은 얼마인가요?','계약금액')
    add('sum_named_payment','보증금과 수리비를 합산한 납부액은 얼마인가요?','납부액')
    add('single_operand','보증금을 더한 계약금액은 얼마인가요?','계약금액')
    add('mixed_operations','보증금과 수리비를 합산한 뒤 계약금을 뺀 차액은 얼마인가요?','차액')
    return rows
