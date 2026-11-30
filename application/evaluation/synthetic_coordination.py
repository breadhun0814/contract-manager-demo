"""Predeclared synthetic coordination cases; same author, not independent validation.

Created before the coordination policy changes. Confirmation uses different nouns,
actors and dates but the same structural families. Do not tune on confirmation.
"""


def cases(suite):
    if suite == "development":
        actor, other, obj, second = "구매자", "공급자", "검수 명세서", "출하 명부"
        first, last = "2104-05-14까지", "2104-06-23까지"
        action, another = "송부", "보관"
    elif suite == "confirmation":
        actor, other, obj, second = "위탁자", "수탁자", "정산 확인서", "수선 장부"
        first, last = "2113-08-17까지", "2113-09-26까지"
        action, another = "제출", "반환"
    else:
        raise ValueError(suite)
    a, b = actor + "는", other + "는"
    # All selected nouns above take 를. Do not generate grammatically mismatched particles.
    def item(name, source, obj=obj, verb=action, who=actor, expected=""):
        return {"name": name, "source": source,
                "question": f"{who}의 {obj} {verb} 기한은?",
                "expected_quote": expected, "expected_ref_ids": [1] if expected else [],
                "required_review_ids": []}
    rows = [
        item("two_dates_first", f"{a} {first} {obj}를 {action}하고 {last} {second}를 {action}한다.", expected=first),
        item("two_dates_second", f"{a} {first} {obj}를 {action}하고 {last} {second}를 {action}한다.", obj=second, expected=last),
        item("two_actors_first", f"{a} {first} {obj}를 {action}하고 {b} {last} {obj}를 {action}한다.", expected=first),
        item("two_actors_second", f"{a} {first} {obj}를 {action}하고 {b} {last} {obj}를 {action}한다.", who=other, expected=last),
        item("different_actions_first", f"{a} {first} {obj}를 {action}하며 {last} {second}를 {another}한다.", expected=first),
        item("different_actions_second", f"{a} {first} {obj}를 {action}하며 {last} {second}를 {another}한다.", obj=second, verb=another, expected=last),
        item("object_before_date", f"{a} {obj}를 {first} {action}하고 {second}를 {last} {action}한다.", expected=first),
        item("repeated_actor", f"{a} {first} {obj}를 {action}하고 {a} {last} {second}를 {action}한다.", expected=first),
        item("recipient", f"{a} {other}에게 {first} {obj}를 {action}하고 {last} {second}를 {action}한다.", expected=first),
        item("polite", f"{a} {first} {obj}를 {action}하고 {last} {second}를 {action}합니다.", expected=first),
        item("deontic", f"{a} {first} {obj}를 {action}하며 {last} {second}를 {action}해야 한다.", expected=first),
        item("heading", f"제83조 (이행 안내) {a} {first} {obj}를 {action}하고 {last} {second}를 {action}한다.", expected=first),
        item("dateless_first_answer_second", f"{a} {obj}를 {action}하고 {last} {second}를 {action}한다.", obj=second, expected=last),
        item("shared_prefix_first", f"{a} {first} {obj}를 {action}하고 {second}를 {action}한다.", expected=first),
        item("shared_prefix_second", f"{a} {first} {obj}를 {action}하고 {second}를 {action}한다.", obj=second, expected=first),
        item("third_actor_inherits", f"{a} {first} {second}를 {action}하고 {b} {last} {second}를 {action}하며 {first} {obj}를 {action}한다.", who=other, expected=first),
        item("borrowed_right", f"{a} {obj}를 {action}하고 {last} {second}를 {action}한다."),
        item("borrowed_right_generic", f"{a} {obj}를 {action}하고 {last} {second}를 {action}한다.", who="계약"),
        item("borrowed_left_explicit_actor", f"{a} {first} {second}를 {action}하고 {b} {obj}를 {action}한다.", who=other),
        item("wrong_actor", f"{b} {first} {obj}를 {action}하고 {last} {second}를 {action}한다."),
        item("same_duty_conflict", f"{a} {first} {obj}를 {action}하고 {last} {obj}를 {action}한다."),
        item("conditional", f"승인을 받은 경우 {a} {first} {obj}를 {action}하고 {last} {second}를 {action}한다."),
        item("exception", f"{a} {first} {obj}를 {action}하고 {last} {second}를 {action}한다. 다만 거절된 경우 {obj}를 {action}하지 않는다."),
        item("denial", f"{a} {first} {obj}를 {action}하지 않고 {last} {second}를 {action}한다."),
        item("alternative", f"{a} {first} {obj}를 {action}하거나 {last} {second}를 {action}한다."),
        item("reference", f"제82조에 따라 {a} {first} {obj}를 {action}하고 {last} {second}를 {action}한다."),
        item("quoted_action", f'{a} {first} "{obj}를 {action}하고"라는 표제를 보관하며 {last} {second}를 {action}한다.'),
        item("unknown_subject", f"{a} {first} {second}를 {action}하고 새봄회사는 {last} {obj}를 {action}한다."),
        item("relative_clause", f"{a} {first} {second}를 {action}하고 {obj}를 {action}한다는 소식을 {last} {action}한다."),
        item("permissive", f"{a} {first} {obj}를 {action}하고 {last} {second}를 {action}할 수 있다."),
        item("no_date", f"{a} {obj}를 {action}하고 {second}를 {action}한다."),
        item("unknown_query_actor", f"{a} {first} {obj}를 {action}하고 {last} {second}를 {action}한다.", who="새봄회사"),
    ]
    # Replace the helper's possessive placeholder with a truly actor-free query.
    rows[17]["question"] = f"{obj} {action} 기한은?"
    return rows

