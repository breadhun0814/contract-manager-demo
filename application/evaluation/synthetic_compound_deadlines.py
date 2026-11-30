"""Predeclared fresh action/deadline compound questions, same-author families."""


def cases(suite):
    if suite == "development":
        actor, other, noun, wrong, due = "수탁자", "위탁자", "교신 명부", "수선 명부", "2172-03-21"
        actions = ("제출", "반납", "송부", "등록", "보존")
    elif suite == "confirmation":
        actor, other, noun, wrong, due = "매수인", "매도인", "수선 안내표", "검사 안내표", "2181-06-24"
        actions = ("발송", "교부", "반환", "전송", "보관")
    else:
        raise ValueError(suite)
    rows = []
    def subject(who):
        return who + ("은" if (ord(who[-1]) - ord("가")) % 28 else "는")
    for action in actions:
        source = f"{subject(actor)} {due}까지 {noun}를 {action}한다."
        for suffix in ("일", "기한", "시점", "마감일"):
            rows.append({"name": action + suffix, "source": source,
                         "question": f"{actor}의 {noun} {action}{suffix}{'은' if (ord(suffix[-1]) - ord('가')) % 28 else '는'}?",
                         "expected_quote": due + "까지", "expected_ref_ids": [1], "required_review_ids": []})
        negatives = [
            ("other_actor", source, f"{other}의 {noun} {action}일은?"),
            ("other_object", source, f"{actor}의 {wrong} {action}일은?"),
            ("permission", source.replace(action + "한다", action + "할 수 있다"), f"{actor}의 {noun} {action}일은?"),
            ("quoted_label", f"{subject(actor)} {due}까지 {noun}에 「{action}일」 문구를 표기한다.", f"{actor}의 {noun} {action}일은?"),
        ]
        for name, source, question in negatives:
            rows.append({"name": action + "_" + name, "source": source, "question": question,
                         "expected_quote": "", "expected_ref_ids": [], "required_review_ids": []})
    return rows
