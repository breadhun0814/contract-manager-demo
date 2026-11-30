"""Predeclared literal objects attached to the final action/deadline field in a question."""


def cases(suite):
    if suite=='development':
        owner,other,day='구매자','공급자','2294-03-19'
        fields=(('보고서','제출','기한'),('보증금','반환','일자'),('하자','통지','시한'),('자료명부','발송','일'))
    elif suite=='confirmation':
        owner,other,day='위탁자','수탁자','2295-09-21'
        fields=(('점검명부','보관','기한'),('계약서사본','반납','일자'),('검토결과','보고','기일'),('장비','인도','시점'))
    else:raise ValueError(suite)
    rows=[]
    for obj,action,field in fields:
        particle='을' if (ord(obj[-1])-ord('가'))%28 else '를'
        raw=f'{owner}는 {day}까지 {obj}{particle} {action}한다.'
        question=f'{owner}의 {obj}{action}{field}은?'
        variants=(('positive',raw,True),('other_actor',raw.replace(owner,other),False),
                  ('other_object',f'{owner}는 {day}까지 청구서를 {action}한다.',False),
                  ('conditional',f'{owner}는 검사가 끝난 경우 {day}까지 {obj}{particle} {action}한다.',False))
        for name,source,positive in variants:
            rows.append({'name':obj+'_'+name,'source':source,'question':question,
                         'expected_quote':day+'까지' if positive else '', 'expected_ref_ids':[1] if positive else [],
                         'required_review_ids':[]})
    return rows
