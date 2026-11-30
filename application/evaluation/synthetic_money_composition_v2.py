"""Version2: twelve frozen development families with other-party noise, not independent accuracy data."""
import importlib
import random

MODULES = ("synthetic_amount_evidence", "synthetic_money_claims", "synthetic_money_retrieval",
           "synthetic_money_tokens", "synthetic_money_targets", "synthetic_money_deadline",
           "synthetic_money_kinds", "synthetic_money_conditions", "synthetic_money_requests",
           "synthetic_contract_amount_kinds", "synthetic_money_units", "synthetic_money_notation")


def cases(seed=20261126, count=1000):
    rng=random.Random(seed)
    families=[(name,[row for row in importlib.import_module("evaluation."+name).cases("development")
                     if not (name=="synthetic_money_requests" and row["name"]=="explicit_source_inspection")]) for name in MODULES]
    # A source-inspection query without a named party may legitimately retrieve
    # another party's text; the ownership invariance oracle does not apply to it.
    parents=[(name,rows[index]) for index in range(max(len(rows) for _,rows in families))
             for name,rows in families if index<len(rows)]
    seen=set();rows=[]
    fields=("보증금","대금","수리비","임대료","수수료","총액","합계")
    attempt=0
    while len(rows)<count and attempt<count*20:
        module,parent=parents[attempt] if attempt<len(parents) else rng.choice(parents)
        attempt+=1
        original=[line.strip() for line in parent["source"].splitlines() if line.strip()]
        target=max(len(original),rng.choice((24,64,160,400)))
        available=target-len(original)
        prefix=rng.randint(0,available)

        def noise(number,first,article):
            field=rng.choice(fields)
            topic=field+("은" if (ord(field[-1])-ord("가"))%28 else "는")
            header=f"제{article}조 (독립 기록) " if first else ""
            return f"{header}주식회사 가상독립물류의 {topic} {rng.randint(1,999)*1000:,}원이다. 분류 번호는 N{attempt:05d}-{number:03d}이다."

        before=[noise(n,n==0,9000) for n in range(prefix)]
        after=[noise(n,n==0,9001) for n in range(available-prefix)]
        source="\n".join([*before,*original,*after])
        signature=(source,parent["question"])
        if signature in seen:
            continue
        seen.add(signature)
        assert target<=400 and len(source)<=150000
        rows.append({**parent,"name":f"composition_{len(rows)+1:04d}","source":source,
                     "expected_ref_ids":[key+prefix for key in parent["expected_ref_ids"]],
                     "required_review_ids":[key+prefix for key in parent["required_review_ids"]],
                     "parent_module":module,"parent_case":parent["name"],"source_blocks":target,
                     "noise_prefix":prefix,"noise_suffix":available-prefix})
    assert len(rows)==count
    return rows
