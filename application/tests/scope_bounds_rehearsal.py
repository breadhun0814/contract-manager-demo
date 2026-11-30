"""Observe actual local-model query behavior at the documented source limits."""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import torch
import ai_routes
from tests.restore_rehearsal import open_workspace
from tests.runtime_metadata import source_metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--embed-model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("새 출력 경로를 지정하세요.")
    torch.set_num_threads(4)
    os.environ.update(AI_LOCAL_MODEL=str(args.model.resolve()), AI_LOCAL_ADAPTER=str(args.adapter.resolve()),
                      AI_LOCAL_EMBED_MODEL=str(args.embed_model.resolve()), AI_ALLOW_OPENAI="0",
                      AI_LOCAL_DEVICE="cpu", AI_EXTRACTION_MODE="spans", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    first = "갑은 2098-04-17까지 설비 보고서를 제출한다."
    distractors = [f"을은 2098-05-{day % 28 + 1:02d}까지 설비 보고서를 제출한다." for day in range(399)]
    character_limit = first + "\n" + "x" * (150000 - len(first))
    cases = [
        ("400_actor_control", "\n".join([first, *distractors]), 200, "2098-04-17까지"),
        ("400_last_explicit_denial", "\n".join([first, *distractors[:398], "갑은 설비 보고서 제출 의무가 없다."]), 200, ""),
        ("401_paragraphs_rejected", "\n".join([first, *distractors, "합성 문서 끝."]), 422, None),
        ("150000_characters", character_limit, 200, "2098-04-17까지"),
        ("150001_characters_rejected", character_limit + "x", 422, None),
    ]
    report = {"synthetic": True, "actual_qwen_e5": True, "purpose": "Source-boundary development checks, not production latency.",
              **source_metadata(__file__), "cases": [], "passed": False}
    with TemporaryDirectory() as directory:
        folder = Path(directory)
        with open_workspace(folder, str(args.model.resolve()), initialize=True) as client:
            original_search = ai_routes.search
            for name, text, status, expected in cases:
                response = client.post("/api/contracts", data={"info": json.dumps({"title": "가상 원문 경계 " + name})},
                                       files={"file": ("fiction.txt", text.encode())})
                response.raise_for_status()
                version = response.json()["version"]
                captured = []
                def search(*parameters):
                    hits = original_search(*parameters)
                    captured.extend(block["id"] for block in hits)
                    return hits
                started = perf_counter()
                with patch("ai_routes.search", side_effect=search):
                    answer = client.post(f"/api/versions/{version}/ask", json={"text": "갑의 설비 보고서 제출 기한은?"})
                body = answer.json()
                row = {"case": name, "paragraphs": len(text.splitlines()),
                       "selected_text_characters": sum(len(line) for line in text.splitlines()),
                       "status": answer.status_code, "expected_status": status,
                       "retrieved_ids": captured, "seconds": round(perf_counter()-started, 3), "body": body}
                assert answer.status_code == status, row
                if status == 200:
                    row["expected_quote"] = expected
                    row["correct"] = (body.get("answer") == expected and body.get("verified_answer") is True
                                      if expected else body.get("verified_answer") is False)
                    if not row["correct"] and expected and not body.get("verified_answer"):
                        row["failure_type"] = "retrieval_abstention" if 1 not in captured else "model_or_rule_abstention"
                else:
                    row["correct"] = not captured
                report["cases"].append(row)
                print(json.dumps({key: value for key, value in row.items() if key != "body"}), flush=True)
    report["passed"] = all(row["correct"] for row in report["cases"])
    report["temporary_data_removed"] = not folder.exists()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
