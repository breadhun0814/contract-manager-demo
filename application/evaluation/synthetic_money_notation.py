"""Predeclare exact numeric/currency notation equivalence, never exchange or scaling."""


def cases(suite):
    if suite == 'development':
        owner, field, topic, number = '구매자', '보증금', '보증금은', '12,500'
        forms = (('KRW {n}', '₩{n}', 'EUR'), ('USD {n}', '{n} USD', 'EUR'),
                 ('EUR {n}', '€{n}', 'USD'), ('{n}달러', '${n}', 'EUR'))
    elif suite == 'confirmation':
        owner, field, topic, number = '위탁자', '사용료', '사용료는', '23,600'
        forms = (('JPY {n}', '{n}엔', 'USD'), ('CNY {n}', '{n}위안', 'USD'),
                 ('GBP {n}', '{n}파운드', 'USD'), ('￦{n}', '{n}원', 'USD'))
    else:
        raise ValueError(suite)
    integer = int(number.replace(',', ''))
    rows = []
    for index, (left, right, other) in enumerate(forms):
        first = left.format(n=number)
        variants = (('same', right.format(n=f'+0{integer}.00'), True),
                    ('changed', right.format(n=str(integer + 1)), False),
                    ('currency', f'{integer} {other}', False),
                    ('sign', right.format(n=f'-{integer}'), False))
        for name, second, positive in variants:
            raw = f'{owner}의 {topic} {first}이며 {owner}의 {topic} {second}이다.'
            rows.append({'name':f'{index}_{name}', 'source':raw, 'question':f'{owner}의 {field}는 얼마인가요?',
                         'expected_quote':raw if positive else '', 'expected_ref_ids':[1] if positive else [],
                         'required_review_ids':[] if positive else [1]})
    return rows
