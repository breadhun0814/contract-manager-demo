"""Compare the checked-out local rules with the tracked baseline on new fictional cases."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import types

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from documents import parse
from evidence import choose_evidence
from ml import retrieval_context
from modeling import LocalModel


CASES = [
    ("adjacent_same_duty", "봉인 견본표 제출 기한은?",
     "제6조 (제출) 구매자는 2089-05-06까지 봉인 견본표를 제출한다.\n"
     "다만 복구가 실패한 경우 봉인 견본표를 제출하지 않는다.", "", []),
    ("adjacent_other_duty", "봉인 견본표 제출 기한은?",
     "제6조 (제출) 구매자는 2089-05-06까지 봉인 견본표를 제출한다.\n"
     "다만 복구가 실패한 경우 임시 표찰을 보관하지 않는다.", "2089-05-06까지", [1]),
    ("explicit_reverse", "치수 시트 전송 기한은?",
     "제17조 (전송) 감독실은 2090-04-02까지 치수 시트를 전송한다.\n"
     "제23조 (예외) 제17조에도 불구하고 견본이 폐기된 경우 적용을 면제한다.", "", []),
    ("different_article", "온도 장부 반환 기한은?",
     "제4조 (반환) 운송반은 2091-08-13까지 온도 장부를 반환한다.\n"
     "제9조 (운송) 잠금장치가 고장난 경우 안전판을 재점검한다.", "2091-08-13까지", [1]),
    ("impossible_date", "점화 시험지 보관 기한은?",
     "발주자는 2091-02-29까지 점화 시험지를 보관한다.", "", []),
    ("negative_obligation", "위탁 확인서 발급 기한은?",
     "수탁자는 2092-02-29까지 위탁 확인서를 발급하지 않는다.", "", []),
    ("ordinary_relative", "모터 기록표 보관 기한은?",
     "신규 승인 후 4영업일 이내 모터 기록표를 보관해야 한다.", "4영업일 이내", [1]),
    ("relative_not_absolute", "모터 기록표를 보관하는 실제 날짜는?",
     "신규 승인 후 4영업일 이내 모터 기록표를 보관해야 한다.", "", []),
    ("same_team_suffix", "남부 시설팀의 접속신청서 발송 기한은?",
     "서부 시설팀은 2093-02-17까지 접속신청서를 송부한다.\n"
     "남부 시설팀은 2093-02-26까지 접속신청서를 송부한다.", "2093-02-26까지", [2]),
    ("unmentioned_actor", "중앙 시설팀의 접속신청서 발송 기한은?",
     "서부 시설팀은 2093-02-17까지 접속신청서를 송부한다.\n"
     "남부 시설팀은 2093-02-26까지 접속신청서를 송부한다.", "", []),
    ("compound_target", "채무자의 고온 검사표 제출 기한은?",
     "채무자는 2094-06-11까지 저온 검사표를 제출한다.\n"
     "채무자는 2094-06-24까지 고온검사표를 제출한다.", "2094-06-24까지", [2]),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(2)
    old = types.ModuleType("baseline")
    repo = Path(__file__).resolve().parents[1]
    baseline_commit = "78b09adea83c03521b3d6b5b5b6ea67160e9d058"
    code = subprocess.check_output(["git", "show", f"{baseline_commit}:evidence.py"], cwd=repo)
    exec(compile(code, "baseline/evidence.py", "exec"), old.__dict__)
    model = LocalModel(os.environ["AI_LOCAL_MODEL"], os.environ["AI_LOCAL_ADAPTER"],
                       device="cpu", embedding_path=os.environ["AI_LOCAL_EMBED_MODEL"])
    rows = []
    for name, question, source, text, ids in CASES:
        blocks, _ = parse("fiction.txt", source.encode())
        hits = retrieval_context(blocks, question, model)
        baseline, baseline_refs = old.choose_evidence(model, question, hits)
        current, current_refs = choose_evidence(model, question, hits, source_blocks=blocks)
        report = {"case": name, "expected": [text, ids],
                  "baseline": [baseline, [ref["id"] for ref in baseline_refs]],
                  "local": [current, [ref["id"] for ref in current_refs] if current else []],
                  "local_review_paragraphs": [ref["id"] for ref in current_refs] if not current else []}
        rows.append(report)
        print(json.dumps(report, ensure_ascii=False), flush=True)
    scores = {mode: sum(row[mode] == row["expected"] for row in rows) for mode in ("baseline", "local")}
    result = {"synthetic_development": True, "device": "cpu", "case_count": len(rows),
              "expected_citations": sum(bool(row["expected"][0]) for row in rows),
              "scores": scores, "cases": rows}
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(scores, flush=True)
    return 0 if scores["local"] == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
