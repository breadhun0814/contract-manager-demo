"""New same-author synthetic development and predeclared confirmation cases.

Written before the corresponding inflection change; neither set is an independent
legal accuracy evaluation. Existing fixed final fixtures are not imported here.
"""


def cases(suite="development"):
    profiles = (
        ("운영자", "센서 배열도", "등록", "2093-09-23"),
        ("임차인", "임차 설비", "반환", "2094-03-17"),
        ("발주자", "작업 확인표", "제출", "2095-06-11"),
        ("수탁자", "파손 부품", "반납", "2096-12-07"),
    ) if suite == "development" else (
        ("위탁자", "폐기 장비", "인도", "2097-05-19"),
        ("임대인", "승계 안내문", "통지", "2098-10-13"),
        ("수급인", "절연 측정표", "송부", "2099-02-21"),
    )
    for profile, (actor, noun, action, day) in enumerate(profiles, 1):
        actor_topic = actor + ("은" if (ord(actor[-1]) - 0xAC00) % 28 else "는")
        noun_acc = noun + ("을" if (ord(noun[-1]) - 0xAC00) % 28 else "를")
        nominal = f"{actor}의 {noun} {action} 기한은?"
        plain = f"{actor_topic} {day}까지 {noun_acc} {action}한다."
        other_actor = "공급자"
        prefix = f"{suite}-{profile}"

        def row(kind, question, source, positive, review=()):
            return {"id": prefix + "-" + kind, "kind": kind, "question": question,
                    "source": source, "expected_quote": day + "까지" if positive else "",
                    "expected_ref_ids": [1] if positive else [], "required_review_ids": list(review)}

        yield row("plain_control", nominal, plain, True)
        for index, ending in enumerate(("합니다", "해야한다", "하여야한다"), 1):
            yield row(f"source_form_{index}", nominal, plain.replace(action + "한다", action + ending), True)
        question_endings = ("해야하나요", "합니까", "하나요", "하여야합니까", "해야합니까")
        if suite == "confirmation":
            question_endings = ("하여야하나요", "하는가", "하는지", "해야하는가", "해야하는지")
        for index, ending in enumerate(question_endings, 1):
            yield row(f"question_form_{index}", f"{actor_topic} {noun_acc} 언제까지 {action}{ending}?", plain, True)
        for index, ending in enumerate(("하지않는다", "하지아니한다", "하지않습니다",
                                        "하여서는아니된다", "해서는안된다"), 1):
            denial = f"{actor_topic} {noun_acc} {action}{ending}."
            yield row(f"matching_denial_{index}", nominal, plain + "\n" + denial, False, (1, 2))
        yield row("other_actor_denial", nominal,
                  plain + f"\n{other_actor}는 {noun_acc} {action}하지아니한다.", True)
        yield row("other_object_denial", nominal,
                  plain + f"\n{actor_topic} 보조 자재를 {action}하지아니한다.", True)
        yield row("other_actor_only", nominal, plain.replace(actor_topic, other_actor + "는"), False)
        yield row("other_object_only", nominal, plain.replace(noun_acc, "대체 장치를"), False)
        for index, ending in enumerate(("할수있다", "해도된다"), 1):
            yield row(f"permission_only_{index}", nominal, plain.replace(action + "한다", action + ending), False)
        yield row("conditional", nominal, plain.replace(actor_topic, "정전인 경우 " + actor_topic), False)
        yield row("prohibition_question", f"{actor}의 {noun_acc} {action}해서는안되는 날짜는?", plain, False)
