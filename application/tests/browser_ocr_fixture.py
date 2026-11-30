"""Generate the fictional numeric scan expected by the optional Chrome OCR workflow."""
import argparse
import json
from math import ceil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", required=True)
    parser.add_argument("--output", type=Path, default=Path("runs/browser-ocr.pdf"))
    args = parser.parse_args()
    text = "가상 수급인은 2030-02-03까지 125,000원을 납부한다."
    font = ImageFont.truetype(args.font, 54)
    image = Image.new("RGB", (max(1600, ceil(font.getlength(text)) + 160), 900), "white")
    ImageDraw.Draw(image).text((80, 190), text, font=font, fill="black")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    image.save(args.output, format="PDF", resolution=160)
    print(json.dumps({"synthetic": True, "gold_text": text, "file": str(args.output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
