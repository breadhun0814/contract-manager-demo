"""Manually authored fictional clauses and labels, created for this project in 2026-11."""
from collections import defaultdict
from difflib import SequenceMatcher
import re

def row(split, family, text, labels, rule=None, due=None, defer=False):
    gold = [{"party": p, "action": a, "condition": c, "deadline_text": d,
             "refs": [{"id": 1, "quote": q}]} for p, a, c, d, q in labels]
    for item in gold:
        assert item["refs"][0]["quote"] in text
    return {"synthetic": True, "origin": "manual-2026-11-v1", "split": split,
            "contract": "fiction-" + family, "family": family, "blocks": [{"id": 1, "text": text}],
            "gold": gold, "rule": rule or {"kind":"unknown"}, "due": due or [], "defer": defer}

ROWS = [
    row("train","purchase","매수인은 2031-05-12까지 잔금을 지급한다.",
        [("매수인","잔금 지급","","2031-05-12까지","2031-05-12까지 잔금을 지급한다.")]),
    row("train","repair","하자가 발견되면 수리사는 다음 날까지 임시 장비를 제공한다.",
        [("수리사","임시 장비 제공","하자가 발견되면","다음 날까지","하자가 발견되면 수리사는 다음 날까지 임시 장비를 제공한다.")], defer=True),
    row("train","quarterly","감사팀은 매 분기 마지막 날 보고서를 발행한다.",
        [("감사팀","보고서 발행","","매 분기 마지막 날","매 분기 마지막 날 보고서를 발행한다.")]),
    row("train","definition","여기에서 창고는 별지에 기재된 장소를 뜻한다.",[]),
    row("train","shipping","운송인은 합리적인 기간 안에 파손 사실을 알린다.",
        [("운송인","파손 사실 알림","","합리적인 기간 안에","합리적인 기간 안에 파손 사실을 알린다.")], defer=True),
    row("train","split","제조사는 도면을 제출한다. 검사원은 결과를 통보한다.",
        [("제조사","도면 제출","","","제조사는 도면을 제출한다."),("검사원","결과 통보","","","검사원은 결과를 통보한다.")], defer=True),
    row("train","retention","소송 보존 대상 외의 서류를 수탁자가 폐기한다.",
        [("수탁자","서류 폐기","소송 보존 대상 외","","소송 보존 대상 외의 서류를 수탁자가 폐기한다.")], defer=True),
    row("train","ocr-invoice","수취인온 청구서롤 제춥한다 [인식 훼손].",[],defer=True),
    row("validation","intro","이 문서의 제목은 시설 사용 조건이다.",[]),
    row("validation","dispatch","배차가 확정되면 배차팀이 즉시 기사를 지정한다.",
        [("배차팀","기사 지정","배차가 확정되면","즉시","배차가 확정되면 배차팀이 즉시 기사를 지정한다.")],defer=True),
    row("validation","audit","기록 담당자가 2033-11-25 이전에 감사 기록을 제출한다.",
        [("기록 담당자","감사 기록 제출","","2033-11-25 이전","2033-11-25 이전에 감사 기록을 제출한다.")]),
    row("test","return","임차 장비의 반납 기한은 2032-02-29이며 반납 책임자는 임차인이다.",
        [("임차인","임차 장비 반납","","2032-02-29","임차 장비의 반납 기한은 2032-02-29이며 반납 책임자는 임차인이다.")],
        {"kind":"fixed","date":"2032-02-29"},["2032-02-29"]),
    row("test","notification","승인 통지가 도착한 날을 제외하고 7달력일 안에 대행사가 수락 회신을 한다. 휴일 조정은 없다.",
        [("대행사","수락 회신","승인 통지 도착","7달력일 안","승인 통지가 도착한 날을 제외하고 7달력일 안에 대행사가 수락 회신을 한다.")],
        {"kind":"relative","event":"승인 통지 도착","days":7,"inclusive":False,"unit":"calendar","adjust":"none"},defer=True),
    row("test","classification","위험 등급은 녹색, 주황색, 적색으로 분류된다.",[]),
    row("test","archive","보관 담당자는 2032-01-31부터 매월 같은 날 세 차례 목록을 갱신하며 해당 일이 없으면 월말로 한다.",
        [("보관 담당자","목록 갱신","","2032-01-31부터 매월","보관 담당자는 2032-01-31부터 매월 같은 날 세 차례 목록을 갱신하며 해당 일이 없으면 월말로 한다.")],
        {"kind":"monthly","start":"2032-01-31","count":3,"short_month":"last"},["2032-01-31","2032-02-29","2032-03-31"]),
    row("test","unclear","첨부 명세서 제출 시기는 쌍방 협의로 정한다.",
        [("","첨부 명세서 제출","","쌍방 협의","첨부 명세서 제출 시기는 쌍방 협의로 정한다.")],defer=True),
]

def splits():
    parts = defaultdict(list)
    group = {}
    for example in ROWS:
        split = example["split"]
        for key in ("contract", "family"):
            identifier = (key, example[key])
            if group.setdefault(identifier, split) != split:
                raise ValueError("계약 또는 템플릿이 다른 분할에도 있습니다.")
        parts[split].append(example)
    for i, row in enumerate(ROWS):
        for other in ROWS[:i]:
            if row["split"] != other["split"]:
                normalize = lambda example: re.sub(r"[\W\d]+", "", example["blocks"][0]["text"])
                if SequenceMatcher(None, normalize(row), normalize(other)).ratio() >= .82:
                    raise ValueError("분할 간 유사 문장을 검토하세요.")
    return parts

