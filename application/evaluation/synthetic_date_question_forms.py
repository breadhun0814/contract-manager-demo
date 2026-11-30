"""New development/confirmation cases for whole temporal interrogatives and natural day nouns."""


def cases(suite):
    if suite=='development':
        actor,other,obj,action,day='구매자','공급자','보고서','제출','2291-03-17'
        forms=('언제인가요','언제입니까','언제까지예요','언제까지일까요','언제인지요')
        dayforms=('보고서를 제출하는 날','보고서 제출날','보고서를 제출할 날')
    elif suite=='confirmation':
        actor,other,obj,action,day='위탁자','수탁자','증명서','발급','2292-08-23'
        forms=('언제예요','언제일까요','언제까지입니까','언제까지인가','언제까지인지요')
        dayforms=('증명서를 발급하는날','증명서 발급할날','증명서를 발급하는 날')
    else:raise ValueError(suite)
    raw=f'{actor}는 {day}까지 {obj}를 {action}한다.'
    variants=[(f'{actor}의 {obj}는 {form}?',f'interrogative_{n}') for n,form in enumerate(forms)]
    variants += [(f'{actor}의 {phrase}은?',f'day_{n}') for n,phrase in enumerate(dayforms)]
    rows=[]
    for question,name in variants:
        for suffix,source,positive in [('positive',raw,True),
              ('other_actor',raw.replace(actor,other),False),
              ('conditional',f'{actor}는 검사가 완료된 경우 {day}까지 {obj}를 {action}한다.',False)]:
            rows.append({'name':name+'_'+suffix,'source':source,'question':question,
                         'expected_quote':day+'까지' if positive else '',
                         'expected_ref_ids':[1] if positive else [],'required_review_ids':[]})
    return rows
