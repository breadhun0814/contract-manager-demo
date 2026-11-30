"""Exercise the largest allowed all-white PDF and adjacent rejection limits."""
import argparse
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter

import psutil
from pypdf import PdfWriter

from tests.restore_rehearsal import open_workspace
from tests.runtime_metadata import source_metadata


def pdf(pages, side):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(side, side)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("runs/ocr-resource.json"))
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = {"synthetic": True, "purpose": "Page/resource bounds, not OCR accuracy.",
              **source_metadata(__file__), "passed": False, "cases": []}
    process = psutil.Process()
    samples, stopped = [], Event()
    def sample():
        while not stopped.is_set():
            samples.append(process.memory_info().rss / 2**20)
            stopped.wait(.05)
    sampler = Thread(target=sample, daemon=True)
    sampler.start()
    started = perf_counter()
    try:
        with TemporaryDirectory() as directory, open_workspace(Path(directory), "", initialize=True) as client:
            for pages, side in ((100, 1580), (1, 1600), (101, 300)):
                raw = pdf(pages, side)
                tick = perf_counter()
                uploaded = client.post("/api/contracts", data={"info": json.dumps({"title": f"가상 경계 {pages}-{side}"})},
                                       files={"file": ("synthetic-boundary.pdf", raw)})
                record = {"pages": pages, "side_points": side, "bytes": len(raw), "upload_status": uploaded.status_code}
                if pages > 100:
                    assert uploaded.status_code == 422, uploaded.text
                else:
                    uploaded.raise_for_status()
                    contract, version = uploaded.json()["id"], uploaded.json()["version"]
                    response = client.post(f"/api/versions/{version}/ocr")
                    assert response.status_code == 422, response.text
                    record.update(ocr_status=response.status_code, detail=response.json()["detail"])
                    current = client.get(f"/api/contracts/{contract}").json()["versions"][0]
                    assert current["state"] == "ocr_required" and not current["blocks"], current
                    assert client.get(f"/api/versions/{version}/original").content == raw
                record["seconds"] = round(perf_counter() - tick, 3)
                report["cases"].append(record)
                print(json.dumps(record, ensure_ascii=False), flush=True)
        report.update(passed=True, temporary_stores_removed=True)
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
        raise
    finally:
        stopped.set()
        sampler.join(timeout=2)
        report.update(elapsed_seconds=round(perf_counter() - started, 3), sampled_peak_rss_mib=round(max(samples), 2),
                      final_rss_mib=round(process.memory_info().rss / 2**20, 2))
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
