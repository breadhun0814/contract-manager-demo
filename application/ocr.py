import csv
import io
import os
import shutil
import subprocess
from itertools import groupby
from statistics import median
from time import monotonic

import pdfplumber


def executable():
    return shutil.which(os.getenv("OCR_TESSERACT", "tesseract"))


def read_lines(data, bounds, size):
    records = csv.DictReader(io.StringIO(data), delimiter="\t", quoting=csv.QUOTE_NONE)
    if not {"level", "text", "left", "top", "width", "height", "block_num", "par_num", "line_num", "conf"}.issubset(
            records.fieldnames or []):
        raise ValueError("Tesseract TSV 응답을 읽을 수 없습니다.")
    words = (row for row in records if row["level"] == "5" and row["text"].strip())
    x0, top, x1, bottom = bounds
    scale_x, scale_y = (x1 - x0) / size[0], (bottom - top) / size[1]
    for _, group in groupby(words, lambda row: (row["block_num"], row["par_num"], row["line_num"])):
        line = list(group)
        left = min(int(word["left"]) for word in line)
        upper = min(int(word["top"]) for word in line)
        right = max(int(word["left"]) + int(word["width"]) for word in line)
        lower = max(int(word["top"]) + int(word["height"]) for word in line)
        threshold = median(int(word["height"]) for word in line) * .26
        text = line[0]["text"].strip()
        for previous, word in zip(line, line[1:]):
            gap = int(word["left"]) - int(previous["left"]) - int(previous["width"])
            text += (" " if gap > threshold else "") + word["text"].strip()
        confidence = sum(float(word["conf"]) for word in line) / len(line)
        yield text, [
            x0 + left * scale_x, top + upper * scale_y,
            x0 + right * scale_x, top + lower * scale_y,
        ], confidence


def coverage(lines):
    return sum(sum(char.isalnum() for char in text) * max(0, confidence) / 100
               for text, _, confidence in lines)


def recognize(raw, source, tool, *, start_page=1):
    language = os.getenv("OCR_LANGUAGES", "kor+eng")
    command = [tool, "stdin", "stdout", "-l", language, "--dpi", "240", "-c", "tessedit_create_tsv=1"]
    if directory := os.getenv("OCR_TESSDATA"):
        command += ["--tessdata-dir", directory]
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    blocks = list(source)
    seen = {block["page"] for block in source}
    next_id = max((block["id"] for block in blocks), default=0) + 1
    blank_pages = []
    processed = 0
    expires = monotonic() + 180
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        if type(start_page) is not int or not 1 <= start_page <= len(pdf.pages):
            raise ValueError("OCR 시작 페이지가 PDF 페이지 범위를 벗어납니다.")
        missing = [page for page in pdf.pages if page.page_number not in seen]
        for page in (page for page in missing if page.page_number >= start_page):
            if processed >= 20:
                break
            if monotonic() >= expires:
                raise TimeoutError("OCR 처리 시간이 초과됐습니다.")
            if page.width * page.height > 2_500_000:
                raise ValueError("OCR 페이지의 크기 한도를 넘었습니다.")
            image = page.to_image(resolution=240).original
            # Skip only an exactly white rendering. Faint ink, marks and noise remain unresolved if OCR fails.
            if image.convert("RGB").getextrema() == ((255, 255), (255, 255), (255, 255)):
                seen.add(page.page_number)
                blank_pages.append(page.page_number)
                continue
            processed += 1
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            lines = []
            chosen_mode = "3"
            for mode in ("3", "6", "11"):
                if mode == "11" and coverage(lines) >= 8:
                    break
                remaining = expires - monotonic()
                if remaining <= 0:
                    raise TimeoutError("OCR 처리 시간이 초과됐습니다.")
                result = subprocess.run([*command, "--psm", mode], input=buffer.getvalue(),
                                        capture_output=True, timeout=min(30, remaining), check=True, **options)
                if len(result.stdout) > 3_000_000:
                    raise ValueError("OCR 출력 크기 한도를 넘었습니다.")
                detected = list(read_lines(result.stdout.decode("utf-8-sig"), page.bbox, image.size))
                if coverage(detected) > coverage(lines) * 1.12:
                    lines = detected
                    chosen_mode = mode
            for text, box, _ in lines:
                blocks.append({"id": next_id, "page": page.page_number, "text": text,
                               "box": box, "source": "ocr", "engine": "tesseract", "language": language,
                               "layout_mode": chosen_mode})
                seen.add(page.page_number)
                next_id += 1
        unresolved = [page.page_number for page in missing if page.page_number not in seen]
    if len(blocks) > 5000 or sum(len(block["text"]) for block in blocks) > 500_000:
        raise ValueError("OCR을 포함한 문서 텍스트 한도를 넘었습니다.")
    return sorted(blocks, key=lambda item: (item["page"], item["id"])), unresolved, blank_pages
