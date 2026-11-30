import io
import zipfile

MAX_BYTES = 8 * 1024 * 1024


def parse(filename, raw):
    suffix = filename.lower().rsplit(".", 1)[-1]
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("파일은 1바이트 이상 8 MiB 이하여야 합니다.")
    blocks = []
    state = "parsed"

    def add(text, page=None, box=None):
        if text.strip():
            blocks.append({"id": len(blocks) + 1, "page": page, "text": text, "box": box})

    if suffix == "txt" and not raw.startswith((b"%PDF-", b"PK")) and b"\0" not in raw:
        for line in raw.decode("utf-8-sig").splitlines():
            add(line)
    elif suffix == "pdf" and raw.startswith(b"%PDF-"):
        import pdfplumber
        with pdfplumber.open(io.BytesIO(raw)) as document:
            if len(document.pages) > 100:
                raise ValueError("PDF는 100페이지 이하여야 합니다.")
            for page in document.pages:
                before = len(blocks)
                for line in page.extract_text_lines(return_chars=False):
                    add(line["text"], page.page_number,
                        [line[k] for k in ("x0", "top", "x1", "bottom")])
                for table in page.extract_tables():
                    for row in table:
                        add(" | ".join(cell or "" for cell in row), page.page_number)
                if before == len(blocks):
                    state = "ocr_required"
    elif suffix == "docx" and raw.startswith(b"PK"):
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if ("word/document.xml" not in archive.namelist()
                    or sum(item.file_size for item in archive.infolist()) > 32 * 1024 * 1024):
                raise ValueError("유효한 DOCX가 아니거나 압축 해제 크기 제한을 넘었습니다.")
        for item in Document(io.BytesIO(raw)).iter_inner_content():
            if isinstance(item, Paragraph):
                add(item.text)
            elif isinstance(item, Table):
                for row in item.rows:
                    add(" | ".join(cell.text for cell in row.cells))
    else:
        raise ValueError("지원하는 파일은 PDF, DOCX, UTF-8 TXT입니다.")
    if len(blocks) > 5000 or sum(len(b["text"]) for b in blocks) > 500_000:
        raise ValueError("문서 텍스트 한도를 넘었습니다.")
    if not blocks and state != "ocr_required":
        raise ValueError("읽을 수 있는 텍스트가 없습니다.")
    return blocks, state


def citations(blocks, references):
    by_id = {block["id"]: block for block in blocks}
    result = []
    for entry in references:
        if not isinstance(entry, dict) or type(entry.get("id")) is not int:
            raise ValueError("근거 문단 번호를 확인하세요.")
        block = by_id.get(entry["id"])
        quote = entry.get("quote")
        corrected = None
        correction_id = entry.get("correction_id")
        if correction_id is not None:
            if block is None or block.get("source") != "ocr" or type(correction_id) is not int:
                raise ValueError("OCR 보정 기록을 확인하세요.")
            corrected = next((record for record in block.get("corrections", [])
                              if record["id"] == correction_id), None)
            if corrected is None:
                raise ValueError("선택한 OCR 보정 기록이 없습니다.")
        narrative = corrected["text"] if corrected else block["text"] if block else ""
        start = entry.get("start", narrative.find(quote) if isinstance(quote, str) else -1)
        if (block is None or not isinstance(quote, str) or not quote.strip()
                or type(start) is not int or start < 0
                or narrative[start:start + len(quote)] != quote):
            raise ValueError("인용문과 원문 위치가 일치해야 합니다.")
        result.append({"id": block["id"], "page": block["page"], "quote": quote,
                       "start": start, "end": start + len(quote), "box": block["box"]})
        if block.get("source") == "ocr":
            result[-1].update(source="ocr", engine=block["engine"], language=block["language"])
        if corrected:
            result[-1].update(source="ocr_corrected", correction_id=corrected["id"])
    if not result:
        raise ValueError("원문 근거를 한 개 이상 선택하세요.")
    return result

