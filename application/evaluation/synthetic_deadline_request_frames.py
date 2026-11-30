"""Predeclared deadline questions asking what the date is, preserving role and condition checks."""


def cases(suite):
    if suite=='development':
        owner,obj,action,field,day='구매자','보고서','제출','기한','2298-02-17'
        forms=('뭔가요','무엇인가요','어떻게되나요','어떻게돼요')
    elif suite=='confirmation':
        owner,obj,action,field,day='위탁자','증명서','발급','시한','2299-07-21'
        forms=('무엇입니까','무엇인지요','뭔가','어떻게됩니까')
    else:raise ValueError(suite)
    raw=f'{owner}는 {day}까지 {obj}를 {action}한다.'
    rows=[]
    for n,form in enumerate(forms):
        for name,source,positive in [('positive',raw,True),
            ('other_object',f'{owner}는 {day}까지 청구서를 {action}한다.',False),
            ('conditional',f'{owner}는 검사가 끝난 경우 {day}까지 {obj}를 {action}한다.',False),
            ('permission',f'{owner}는 {day}까지 {obj}를 {action}할 수 있다.',False)]:
            rows.append({'name':f'{n}_{name}','source':source,'question':f'{obj} {field}은 {form}?',
                         'expected_quote':day+'까지' if positive else '', 'expected_ref_ids':[1] if positive else [],'required_review_ids':[]})
    return rows
