"""Predeclared new object-identity/spacing families, same-author synthetic data."""


def cases(suite):
    if suite == "development":
        actor, due, other_date = "임차인", "2193-03-23", "2193-04-25"
        pairs = (("계측 기록", "계측 명부"), ("연구 검사 일람표", "운송 검사 일람표"),
                 ("해외 영업 검사 명부", "국내 영업 검사 명부"),
                 ("반환 명세서", "교부 명세서"), ("납품 검증 일람표", "설치 검증 일람표"))
    elif suite == "confirmation":
        actor, due, other_date = "임대인", "2201-06-24", "2201-07-26"
        pairs = (("수선 기록", "수선 명부"), ("설비 정비 점검표", "차량 정비 점검표"),
                 ("북측 창고 검사 장부", "남측 창고 검사 장부"),
                 ("발송 확인서", "등록 확인서"), ("수거 대조 점검표", "반환 대조 점검표"))
    else:
        raise ValueError(suite)
    rows = []
    def source(noun, date=due):
        particle = "을" if (ord(noun[-1]) - ord("가")) % 28 else "를"
        return f"{actor}은 {date}까지 {noun}{particle} 제출한다."
    def add(name, raw, obj, expected=""):
        rows.append({"name": name, "source": raw, "question": f"{actor}의 {obj} 제출기한은?",
                     "expected_quote": expected, "expected_ref_ids": [1] if expected else [], "required_review_ids": []})
    for noun, other in pairs:
        compact = "".join(noun.split())
        partial = noun.replace(" ", "", 1)
        add(noun + "_query_compact", source(noun), compact, due + "까지")
        add(noun + "_source_compact", source(compact), noun, due + "까지")
        add(noun + "_source_partial", source(partial), noun, due + "까지")
        add(noun + "_qualified_mismatch", source(other), noun)
        add(noun + "_reverse_mismatch", source(noun), other)
        add(noun + "_within_token_prefix", source("미" + compact), compact)
        add(noun + "_two_object_dates", source(noun) + "\n" + source(other, other_date), noun, due + "까지")
        add(noun + "_condition", source(noun) + " 다만 폐쇄된 경우 제출하지 않는다.", noun)
    return rows
