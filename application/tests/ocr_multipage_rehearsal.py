"""Observe partial OCR, a second batch, mixed page sizes and unresolved synthetic pages."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from PIL import Image, ImageDraw, ImageFont
import pdfplumber
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from ocr import executable
from tests.restore_rehearsal import open_workspace
from tests.runtime_metadata import source_metadata


def fixture(font_path):
    writer = PdfWriter()
    digital = writer.add_blank_page(600, 800)
    digital[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({
        NameObject("/F1"): DictionaryObject({NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})})})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 18 Tf 50 650 Td (Fictional digital source 2078-01-11.) Tj ET")
    digital.replace_contents(stream)
    font = ImageFont.truetype(str(font_path), 40)
    readers = []
    for number in range(1, 23):
        size = (1400, 1000) if number % 2 else (1000, 1400)
        image = Image.new("RGB", size, "white")
        draw = ImageDraw.Draw(image)
        draw.text((65, 120), f"가상 문서 {number:02d}", font=font, fill="black")
        draw.text((65, 230), "2078-03-19까지 자료 27개를 제출한다.", font=font, fill="black")
        buffer = io.BytesIO()
        image.save(buffer, format="PDF", resolution=160)
        image.close()
        reader = PdfReader(io.BytesIO(buffer.getvalue()))
        readers.append(reader)
        page = reader.pages[0]
        if number == 22:
            page.rotate(90)
        writer.add_page(page)
    writer.add_blank_page(600, 800)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("runs/ocr-multipage.json"))
    args = parser.parse_args()
    if not executable():
        parser.error("OCR_TESSERACT와 한국어 언어 데이터를 설정하세요.")
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    raw = fixture(args.font)
    args.output.with_suffix(".pdf").write_bytes(raw)
    report = {"synthetic": True, "purpose": "Batch lifecycle and visible unresolved pages; not enterprise OCR accuracy.",
              "engine": subprocess.check_output([executable(), "--version"], text=True,
                  **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {})).splitlines()[0],
              "languages": os.getenv("OCR_LANGUAGES", "kor+eng"),
              "font_sha256": hashlib.sha256(args.font.read_bytes()).hexdigest(),
              "pages": 24, "digital_page": 1, "upright_scan_pages": list(range(2, 23)),
              "sideways_scan_page": 23, "blank_page": 24, "pdf_sha256": hashlib.sha256(raw).hexdigest(),
              **source_metadata(__file__), "passed": False, "batches": []}
    started = perf_counter()
    try:
        with TemporaryDirectory() as directory, open_workspace(Path(directory), "", initialize=True) as client:
            response = client.post("/api/contracts", data={"info": json.dumps({"title": "가상 혼합 PDF 처리"})},
                                   files={"file": ("synthetic-mixed.pdf", raw)})
            response.raise_for_status()
            contract, version = response.json()["id"], response.json()["version"]
            def detail():
                response = client.get(f"/api/contracts/{contract}")
                response.raise_for_status()
                return response.json()["versions"][0]
            original = detail()["blocks"]
            assert original and all(block["page"] == 1 for block in original), original
            assert detail()["state"] == "ocr_required"
            for number in (1, 2, 3):
                before = detail()["blocks"]
                tick = perf_counter()
                response = client.post(f"/api/versions/{version}/ocr")
                response.raise_for_status()
                current = detail()
                by_id = {block["id"]: block for block in current["blocks"]}
                assert len(by_id) == len(current["blocks"])
                assert all(by_id[block["id"]] == block for block in before), "Earlier OCR or digital text changed."
                assert current["blocks"] == sorted(current["blocks"], key=lambda block: (block["page"], block["id"]))
                pending = response.json()["unresolved_pages"]
                if number == 1:
                    assert all(block["page"] <= 21 for block in current["blocks"])
                    assert {22, 23, 24}.issubset(pending), pending
                if number == 1:
                    assert 24 in pending and current["state"] == "ocr_required", pending
                else:
                    assert pending == [] and current["state"] == "parsed_ocr", pending
                    if number == 2:
                        assert response.json()["blank_pages"] == [24], response.text
                pages = sorted({block["page"] for block in current["blocks"] if block.get("source") == "ocr"})
                record = {"batch": number, "seconds": round(perf_counter() - tick, 3), "state": current["state"],
                          "ocr_pages": pages, "unresolved_pages": pending, "blank_pages": response.json().get("blank_pages", []),
                          "blocks": len(current["blocks"])}
                report["batches"].append(record)
                print(json.dumps(record), flush=True)
            ocr_blocks = [block for block in current["blocks"] if block.get("source") == "ocr"]
            assert ocr_blocks
            block = next(block for block in ocr_blocks if block["page"] == 2)
            preview = client.get(f"/api/versions/{version}/regions/{block['id']}")
            preview.raise_for_status()
            assert preview.content.startswith(b"\x89PNG")
            assert client.get(f"/api/versions/{version}/original").content == raw
            # Report recognizable date strings without using this observation to tune OCR rules.
            report["upright_pages_with_exact_date"] = [page for page in range(2, 23) if any(
                "2078-03-19" in block["text"] for block in ocr_blocks if block["page"] == page)]
            report["sideways_text"] = [block["text"] for block in ocr_blocks if block["page"] == 23]
            report["sideways_page_has_exact_date"] = any("2078-03-19" in text for text in report["sideways_text"])
            with pdfplumber.open(io.BytesIO(raw)) as pdf:
                bounds = {page.page_number: page.bbox for page in pdf.pages}
            def inside(block):
                x0, top, x1, bottom = block["box"]
                left, upper, right, lower = bounds[block["page"]]
                return left <= x0 < x1 <= right and upper <= top < bottom <= lower
            report["all_coordinates_valid"] = all(inside(block) for block in ocr_blocks)
            assert report["all_coordinates_valid"]
            report.update(passed=True, digital_text_preserved=True, source_bytes_preserved=True,
                          region_png_downloaded=True, white_blank_page_handled=True)
    finally:
        report["elapsed_seconds"] = round(perf_counter() - started, 3)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key not in ("sideways_text", "runtime_files_sha256")}), flush=True)


if __name__ == "__main__":
    main()
