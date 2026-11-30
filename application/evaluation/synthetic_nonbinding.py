"""Fresh final development probes: explicit permission, plans and completion reports."""


def cases(suite):
    actor, obj, date = (("임차인", "교신 명부", "2222-03-24") if suite == "development"
                        else ("임대인", "설비 대조표", "2231-06-25"))
    if suite not in {"development", "confirmation"}:
        raise ValueError(suite)
    rows = []
    for action in ("제출", "반환", "송부"):
        ability_particle = "이" if (ord(action[-1]) - ord("가")) % 28 else "가"
        endings = ((f"{obj}의 {action}{ability_particle} 가능하다", ""),
                   (f"{obj}를 {action}할 권리가 있다", ""),
                   (f"{obj}를 {action}할 예정이다", ""),
                   (f"{obj}의 {action}{'을' if ability_particle == '이' else '를'} 완료했다", ""),
                   (f"{obj}를 {action}한다", date + "까지"),
                   (f"{obj}를 {action}해야 한다", date + "까지"),
                   (f"{obj}를 {action}합니다", date + "까지"))
        for index, (text, expected) in enumerate(endings):
            rows.append({"name": f"{action}-{index}", "source": f"{actor}은 {date}까지 {text}.",
                         "question": f"{actor}의 {obj} {action}일은?", "expected_quote": expected,
                         "expected_ref_ids": [1] if expected else [], "required_review_ids": []})
    return rows
