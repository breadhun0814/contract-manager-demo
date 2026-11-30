"""New whole-word Korean obligation questions; source questions and permissions stay unverified."""


def cases(suite):
    if suite=='development':
        owner,obj,action,day='구매자','보고서','제출','2297-10-17'
        questions=(f'{obj}를 언제 {action}해야해요?',f'{obj}를 언제 {action}하나?',
                   f'{obj} {action}해야할기한은?',f'{obj}{action}해야하는기한은?')
    elif suite=='confirmation':
        owner,obj,action,day='위탁자','증명서','발급','2298-11-19'
        questions=(f'{obj}를 언제 {action}해야하죠?',f'{obj}를 언제 {action}하여야하나?',
                   f'{obj} {action}하여야할기일은?',f'{obj}{action}할시한은?')
    else:raise ValueError(suite)
    raw=f'{owner}는 {day}까지 {obj}를 {action}한다.'
    rows=[]
    for n,question in enumerate(questions):
        for name,source,positive in [('positive',raw,True),
             ('other_object',f'{owner}는 {day}까지 청구서를 {action}한다.',False),
             ('conditional',f'{owner}는 검사가 끝난 경우 {day}까지 {obj}를 {action}한다.',False),
             ('permission',f'{owner}는 {day}까지 {obj}를 {action}할 수 있다.',False)]:
            rows.append({'name':f'{n}_{name}','source':source,'question':question,
                         'expected_quote':day+'까지' if positive else '', 'expected_ref_ids':[1] if positive else [],
                         'required_review_ids':[]})
    return rows
