"""OCR accuracy measurement using generated fictional scans with recorded transformations."""
import argparse
import io
import json
import os
from math import ceil
import re
import statistics
import subprocess
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageDraw, ImageFont

from ocr import executable, recognize

FIXTURES = (
    ("clear-form", 48, 0, ("가상 계약 기록", "도급인은 2070-03-15까지 대금 75만원을 지급한다.")),
    ("small-print", 26, 0, ("가상 거래 안내", "납품 담당자는 2070-04-28까지 17개 부품을 등록한다.")),
    ("rotated-right", 42, 1.8, ("가상의 시설 관리 약정", "가상 운영부는 2070-06-02까지 진단서를 내야 한다.")),
    ("rotated-left", 46, -1.5, ("가상 요금 정산 기록", "가상 발주처는 계량 확인 후 12영업일 이내에 회신한다.")),
    ("one-line", 53, 0, ("가상 작업자가 경고장이 접수되면 보호구 명세를 제출한다.",)),
    ("amount-comma", 49, 0, ("가상 회계 검사", "가상 사업체의 예치금은 1,350,000원이며 2071-07-31까지 납부한다.")),
    ("reduced-contrast", 34, .6, ("가상 목록 갱신 계약", "가상 편집실은 2071-09-25까지 변경 내역 24건을 검토한다.")),
    ("repeated-numbers", 39, 0, ("가상 구간 일정", "제11조 수량은 89개이고, 제17조의 기한은 2071-11-19이다.")),
)
HOLDOUT = (
    ("holdout-technical", 43, 0, ("가상 설비의 이행 기록", "기술 확인자는 2072-01-08까지 검사표를 등록한다.")),
    ("holdout-form-small", 24, 0, ("가상 인수 대장", "관리 대상 2대, 추가 신청 17건", "추가 자료는 2072-04-16까지 송달한다.")),
    ("holdout-rotate-r", 41, 2.4, ("가상 비용 반환 합의", "가상 기획부는 2072-06-09까지 반납비 270만원을 반환한다.")),
    ("holdout-rotate-l", 38, -2.2, ("가상 물품 수납 확인", "가상 출고실은 수거 확인 후 9영업일 이내 출고표를 받는다.")),
    ("holdout-single", 50, 0, ("반납 목록은 가상 안내소에서 직접 수정한다.",)),
    ("holdout-many-numbers", 45, .7, ("가상 이관 비용 명세", "이관 수량 164개, 배송비 1,090,000원, 기한은 2072-10-21이다.")),
    ("holdout-contrast", 29, -1.1, ("가상 장비 확인 계약", "가상 기획단은 자재 장부 36장의 값이 맞는지 대조한다.")),
    ("holdout-paragraph", 47, 0, ("가상 증명서 확인일", "제6항 교환일 2072-03-14와 제9항 허가일 2072-03-27은 별개이다.")),
)


def distance(first, second):
    row = list(range(len(second) + 1))
    for i, char in enumerate(first, 1):
        next_row = [i]
        for j, other in enumerate(second, 1):
            next_row.append(min(row[j] + 1, next_row[-1] + 1, row[j - 1] + (char != other)))
        row = next_row
    return row[-1]


def pdf_image(lines, font_file, size, angle, name):
    backdrop = 235 if "contrast" in name else 255
    ink = 128 if "contrast" in name else 0
    font = ImageFont.truetype(font_file, size)
    line_width = max(ceil(font.getlength(line)) for line in lines)
    image = Image.new("RGB", (max(1650, line_width + 180), 1100), (backdrop,)*3)
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((80, 130 + 2*size*i), line, font=font, fill=(ink,)*3)
    if angle:
        image = image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=(backdrop,)*3)
    stream = io.BytesIO()
    image.save(stream, format="PDF", resolution=180)
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--suite", choices=["development","holdout"], default="development")
    args = parser.parse_args()
    tool = executable()
    if not tool:
        parser.error("설정된 Tesseract 실행 파일이 필요합니다.")
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    version = subprocess.run([tool, "--version"], capture_output=True, text=True, check=True, **flags)
    results = []
    for name, size, angle, lines in HOLDOUT if args.suite == "holdout" else FIXTURES:
        raw = pdf_image(lines, args.font, size, angle, name)
        started = perf_counter()
        blocks, missing, _ = recognize(raw, [], tool)
        measured = perf_counter() - started
        output = "\n".join(block["text"] for block in blocks)
        gold = "\n".join(lines)
        norm = lambda text: re.sub(r"\s+", "", text)
        digits = lambda text: re.findall(r"\d+(?:[-,]\d+)*", norm(text))
        results.append({"case":name,"font_size":size,"rotation":angle,"gold":gold,"recognized":output,
                        "cer":distance(norm(gold),norm(output))/len(norm(gold)),
                        "number_sequence_exact":None if not digits(gold) else digits(gold)==digits(output),
                        "unresolved_pages":missing,"seconds":round(measured,3),"block_count":len(blocks)})
    numeric = [row["number_sequence_exact"] for row in results if row["number_sequence_exact"] is not None]
    report = {"synthetic":True,"suite":args.suite,"engine":version.stdout.splitlines()[0],"languages":os.getenv("OCR_LANGUAGES","kor+eng"),
              "cases":results,"mean_character_error_rate_no_whitespace":statistics.mean(r["cer"] for r in results),
              "numeric_sequence_accuracy":statistics.mean(numeric),"numeric_cases":len(numeric),
              "median_seconds":statistics.median(r["seconds"] for r in results)}
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n", encoding="utf-8")
    print(json.dumps({key:value for key,value in report.items() if key!="cases"},ensure_ascii=False))


if __name__ == "__main__":
    main()

