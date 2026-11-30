"""Reproduce OCR capacity rejection and recovery through loopback HTTP and Chrome."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from math import ceil
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic, sleep

import httpx
from PIL import Image, ImageDraw, ImageFont

from tests.restore_rehearsal import open_workspace
from tests.runtime_metadata import source_metadata


def serve(folder, port):
    import api
    import ocr
    import uvicorn
    original, gate, calls = ocr.recognize, Lock(), 0

    def recognize(*args, **kwargs):
        nonlocal calls
        with gate:
            calls += 1
            number = calls
        if number <= 2:
            (folder / f"entered-{number}").write_text("entered", encoding="ascii")
            expires = monotonic() + 45
            while not (folder / "release").exists():
                if monotonic() >= expires:
                    raise TimeoutError("합성 OCR HTTP 작업의 해제 시간 초과")
                sleep(.05)
        return original(*args, **kwargs)

    ocr.recognize = recognize
    uvicorn.run(api.create_app(), host="127.0.0.1", port=port, ws="none", access_log=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", type=Path)
    parser.add_argument("--browser")
    parser.add_argument("--output", type=Path, default=Path("runs/ocr-http.json"))
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--serve", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.serve:
        serve(args.serve, args.port)
        return
    if not args.font or not args.browser:
        parser.error("--font와 --browser를 지정하세요.")
    import ocr
    if not ocr.executable():
        parser.error("실제 Tesseract를 먼저 설정하세요.")
    args.output = args.output.resolve()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = {"synthetic": True, "real_http": True, "real_tesseract": True,
              "purpose": "Live HTTP admission and browser recovery, not throughput or OCR accuracy.",
              "admission_pause_before_real_engine": True, **source_metadata(__file__), "passed": False}
    font = ImageFont.truetype(str(args.font), 54)
    text = "가상 구매자는 2083-06-07까지 321,000원을 지급한다."
    image = Image.new("RGB", (max(1800, ceil(font.getlength(text)) + 160), 800), "white")
    ImageDraw.Draw(image).text((80, 190), text, font=font, fill="black")
    stream = io.BytesIO()
    image.save(stream, format="PDF", resolution=160)
    raw = stream.getvalue()
    scratch = Path("runs/ocr-http-workspaces").resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    started = monotonic()
    try:
        with TemporaryDirectory(prefix="synthetic-", dir=scratch) as directory:
            folder = Path(directory).resolve()
            assert folder.is_relative_to(scratch)
            with open_workspace(folder, "", initialize=True):
                pass
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            origin = f"http://127.0.0.1:{port}"
            env = dict(os.environ, DATABASE_URL="sqlite:///" + (folder / "database.sqlite").as_posix(),
                       AI_LOCAL_MODEL="", AI_LOCAL_ADAPTER="", AI_ALLOW_OPENAI="0", ENABLE_DEMO="0",
                       AI_CHECKPOINT_PATH=str(folder / "analysis.sqlite"), AI_INDEX_PATH=str(folder / "qdrant"),
                       PYTHONUTF8="1", TEST_BASE_URL=origin, TEST_BROWSER_PATH=args.browser, TEST_OCR_GATE=str(folder))
            if args.screenshot:
                env["TEST_OCR_CAPACITY_SCREENSHOT"] = str(args.screenshot.resolve())
            with args.output.with_suffix(".server.log").open("w", encoding="utf-8") as log:
                server = subprocess.Popen([sys.executable, "-m", "tests.ocr_http_rehearsal", "--serve", str(folder),
                                           "--port", str(port)], env=env, stdout=log, stderr=subprocess.STDOUT, **flags)
                browser = None
                try:
                    with httpx.Client(base_url=origin, timeout=200) as client:
                        for _ in range(120):
                            if server.poll() is not None:
                                raise RuntimeError("합성 HTTP 서버 종료")
                            try:
                                if client.get("/", timeout=1).status_code == 200:
                                    break
                            except httpx.TransportError:
                                pass
                            sleep(.25)
                        else:
                            raise TimeoutError("합성 HTTP 서버 준비 실패")
                        login = client.post("/api/login", json={"name": "fiction", "password": "local-rehearsal-password"})
                        login.raise_for_status()
                        client.headers["Authorization"] = "Bearer " + login.json()["token"]
                        documents = []
                        for number in range(1, 4):
                            uploaded = client.post("/api/contracts", data={"info": json.dumps({"title": f"가상 HTTP OCR {number}"})},
                                files={"file": ("fictional-scan.pdf", raw)})
                            uploaded.raise_for_status()
                            documents.append(uploaded.json())
                        def recognize(document):
                            return client.post(f"/api/versions/{document['version']}/ocr", json={})
                        with ThreadPoolExecutor(max_workers=2) as pool:
                            pending = [pool.submit(recognize, document) for document in documents[:2]]
                            expires = monotonic() + 15
                            try:
                                while not all((folder / f"entered-{number}").exists() for number in (1, 2)):
                                    if monotonic() >= expires:
                                        raise TimeoutError("두 OCR 요청이 서버에 도착하지 않았습니다.")
                                    sleep(.05)
                                duplicate = recognize(documents[0])
                                assert duplicate.status_code == 409, duplicate.text
                                browser = subprocess.Popen(["node", "tests/ocr_capacity_browser.mjs"], env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", **flags)
                                statuses = [future.result(timeout=60).status_code for future in pending]
                                assert statuses == [200, 200], statuses
                                (folder / "requests-completed.json").write_text(json.dumps(statuses), encoding="utf-8")
                                output, _ = browser.communicate(timeout=60)
                                args.output.with_suffix(".browser.log").write_text(output, encoding="utf-8")
                                assert browser.returncode == 0, output
                                report.update(json.loads((folder / "browser-result.json").read_text(encoding="utf-8")),
                                              duplicate_status=409, first_two_statuses=statuses)
                            finally:
                                (folder / "release").write_text("release", encoding="ascii")
                        for document in documents:
                            detail = client.get(f"/api/contracts/{document['id']}").json()["versions"][0]
                            assert detail["state"] == "parsed_ocr" and detail["blocks"]
                            assert client.get(f"/api/versions/{document['version']}/original").content == raw
                        report.update(recognized_documents=3, original_bytes_preserved=True,
                                      source_sha256=hashlib.sha256(raw).hexdigest())
                finally:
                    for process in (browser, server):
                        if process is not None and process.poll() is None:
                            if os.name == "nt":
                                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=True,
                                               stdout=subprocess.DEVNULL, **flags)
                            else:
                                process.terminate()
                            process.wait(timeout=15)
                    report["owned_processes_stopped"] = True
        report.update(passed=True, temporary_stores_removed=True)
    except Exception as error:
        report["error_type"] = type(error).__name__
        raise
    finally:
        report["elapsed_seconds"] = round(monotonic() - started, 3)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
