"""Exercise OCR admission with three fictional scans and the real local engine."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Lock
from time import perf_counter
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

import ocr
from tests.restore_rehearsal import open_workspace
from tests.runtime_metadata import source_metadata


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("runs/ocr-capacity.json"))
    args = parser.parse_args()
    if not ocr.executable():
        parser.error("실제 Tesseract를 먼저 설정하세요.")
    font = ImageFont.truetype(str(args.font), 54)
    text = "가상 구매자는 2082-05-06까지 123,000원을 지급한다."
    image = Image.new("RGB", (max(1800, ceil(font.getlength(text)) + 160), 800), "white")
    ImageDraw.Draw(image).text((80, 190), text, font=font, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PDF", resolution=160)
    raw = buffer.getvalue()
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = {"synthetic": True, "real_tesseract": True,
              "purpose": "OCR admission, duplicate rejection and retry; not recognition accuracy or throughput.",
              "admission_pause_before_real_engine": True, "source_sha256": hashlib.sha256(raw).hexdigest(),
              **source_metadata(__file__), "passed": False}
    started = perf_counter()
    real_recognize = ocr.recognize
    entered, release, gate = Barrier(3), Event(), Lock()
    counters = {"calls": 0, "active": 0, "peak": 0}

    def paused_recognize(*args, **kwargs):
        with gate:
            counters["calls"] += 1
            call = counters["calls"]
            counters["active"] += 1
            counters["peak"] = max(counters["peak"], counters["active"])
        try:
            if call <= 2:
                entered.wait(timeout=15)
                if not release.wait(15):
                    raise RuntimeError("합성 동시 OCR의 해제 신호가 없습니다.")
            return real_recognize(*args, **kwargs)
        finally:
            with gate:
                counters["active"] -= 1

    scratch = Path("runs/ocr-capacity-workspaces").resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        with TemporaryDirectory(prefix="synthetic-", dir=scratch) as directory:
            folder = Path(directory).resolve()
            assert folder.is_relative_to(scratch)
            with open_workspace(folder, "", initialize=True) as client:
                documents = []
                for number in range(3):
                    uploaded = client.post("/api/contracts", data={"info": json.dumps({"title": f"가상 동시 OCR {number}"})},
                        files={"file": ("fictional-scan.pdf", raw)})
                    uploaded.raise_for_status()
                    documents.append(uploaded.json())

                def recognize(document):
                    return client.post(f"/api/versions/{document['version']}/ocr", json={})

                with patch("ocr.recognize", side_effect=paused_recognize), ThreadPoolExecutor(max_workers=2) as pool:
                    pending = [pool.submit(recognize, document) for document in documents[:2]]
                    try:
                        entered.wait(timeout=15)
                        duplicate = recognize(documents[0])
                        excess = recognize(documents[2])
                        assert duplicate.status_code == 409, duplicate.text
                        assert excess.status_code == 503, excess.text
                        report.update(duplicate_status=409, excess_status=503)
                    finally:
                        release.set()
                    for result in pending:
                        response = result.result(timeout=200)
                        response.raise_for_status()
                        assert response.json()["state"] == "parsed_ocr", response.text
                    retry = recognize(documents[2])
                    retry.raise_for_status()
                    assert retry.json()["state"] == "parsed_ocr", retry.text
                    report["retry_after_capacity_status"] = retry.status_code
                for document in documents:
                    version = client.get(f"/api/contracts/{document['id']}").json()["versions"][0]
                    assert version["blocks"] and all(block.get("source") == "ocr" for block in version["blocks"])
                    assert client.get(f"/api/versions/{document['version']}/original").content == raw
                assert counters == {"calls": 3, "active": 0, "peak": 2}, counters
        report.update(passed=True, temporary_stores_removed=True, recognized_documents=3,
                      original_bytes_preserved=True, **counters)
    except Exception as error:
        report["error_type"] = type(error).__name__
        raise
    finally:
        report["elapsed_seconds"] = round(perf_counter() - started, 3)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
