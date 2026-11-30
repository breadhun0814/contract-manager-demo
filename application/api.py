import hashlib
import io
import json
import re
import zipfile
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictInt, StringConstraints, ValidationError, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from calendar_export import render_schedule
from clause_links import ClauseLinks, QUALIFIER_MARKER
from deadlines import ZONES, calculate, contains_date, resolve_time
from documents import MAX_BYTES, citations, parse
from http_limits import RequestLimit
from ocr_reviews import review_context as ocr_review_context
from security import identity, login, password_hash, require_contract, require_role, scope
from store import access, calendars, configure, contracts, evidence_files, jobs, now, obligations, transaction, users, versions

CALENDAR = {"version": "사용자 달력 v1", "weekend": [5, 6], "holidays": []}
SEOUL = ZoneInfo("Asia/Seoul")
AuditNote = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

class Credentials(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)

class ContractInfo(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    counterparty: str = ""
    start: date | None = None
    end: date | None = None
    assignee: str = ""

class Rule(BaseModel):
    kind: Literal["unknown", "fixed", "relative", "monthly"] = "unknown"
    date: str | None = None
    local_time: str | None = Field(None, pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    time_zone: str | None = Field(None, max_length=40)
    event: str | None = None
    event_policy: Literal["single", "all_latest", "any_earliest"] = "single"
    event_options: list[str] = Field(default_factory=list, max_length=5)
    days: int | None = Field(None, ge=1, le=366)
    inclusive: bool | None = None
    unit: Literal["calendar", "business"] | None = None
    adjust: Literal["none", "next", "previous"] | None = None
    start: str | None = None
    count: int | None = Field(None, ge=1, le=60)
    short_month: Literal["last", "skip"] | None = None

class Draft(BaseModel):
    party: str = ""
    beneficiary: str = ""
    action: str = Field(min_length=1, max_length=2000)
    target: str = ""
    condition: str = ""
    condition_confirmed: bool = False
    exception: str = ""
    exception_status: Literal["unreviewed", "not_applicable", "applies"] = "unreviewed"
    deadline_text: str = ""
    assignee: str = ""
    reason: str = ""
    rule: Rule = Field(default_factory=Rule)
    events: dict[str, date] = Field(default_factory=dict)
    holidays: list[date] = Field(default_factory=list)
    calendar_id: int | None = None
    refs: list[dict] = Field(min_length=1, max_length=30)
    previous_id: int | None = None

    @field_validator("action", "assignee")
    @classmethod
    def trim_names(cls, value, info):
        value = value.strip()
        if info.field_name == "action" and not value:
            raise ValueError("의무 행위를 입력하세요.")
        return value

class Edit(Draft):
    revision: int

class Transition(BaseModel):
    revision: int
    state: Literal["review", "approved", "rejected", "retired"]
    note: AuditNote = Field(max_length=2000)
    replace_previous: bool = False
    confirm_ocr_numbers: bool = False
    confirm_clause_qualifiers: bool = False
    ocr_review_versions: dict[int, StrictInt] = Field(default_factory=dict, max_length=30)

    @field_validator("ocr_review_versions")
    @classmethod
    def positive_ocr_versions(cls, value):
        if any(identifier <= 0 or revision <= 0 for identifier, revision in value.items()):
            raise ValueError("OCR 문단과 보정 번호는 양수여야 합니다.")
        return value


def qualifier_reasons(data, links, candidates):
    reasons = []
    if data.get("condition", "").strip():
        reasons.append("조건 원문 대조")
    if data.get("exception", "").strip():
        reasons.append("예외 원문 대조")
    if not reasons:
        if any(QUALIFIER_MARKER.search(text) for ref in data["refs"]
               for text in (links.blocks.get(ref["id"], {}).get("text", ""), ref["quote"])):
            reasons.append("인용 문단의 조건·예외 표현 확인")
    if explicit := sum(candidate.get("kind", "reference") == "reference" for candidate in candidates):
        reasons.append(f"다른 조항의 조건·예외 후보 {explicit}건")
    if implicit := len(candidates) - explicit:
        reasons.append(f"명시적 참조 없는 조건·예외 후보 {implicit}건")
    if ambiguous := links.ambiguous_titles(data["refs"]):
        reasons.append("제목 중복으로 원문 대조 필요 · " + ", ".join(f"「{title}」" for title in ambiguous))
    return reasons


def summarize_obligation(item, links):
    candidates = links.candidates(item["data"]["refs"])
    ocr_updates, ocr_versions = ocr_review_context(item, links.blocks)
    return {**item, "qualifier_reasons": qualifier_reasons(item["data"], links, candidates),
            "clause_candidates": candidates, "ocr_updates": ocr_updates,
            "ocr_review_versions": ocr_versions if ocr_updates else {}}

class Progress(BaseModel):
    revision: int
    state: Literal["todo", "doing", "done", "hold"]
    note: AuditNote = Field(max_length=4000)
    evidence: str = Field(default="", max_length=5000)
    occurrence: date | None = None

class AccountInput(Credentials):
    password: str = Field(min_length=12, max_length=256)
    role: Literal["admin", "reviewer", "assignee", "viewer"]

class OCRCorrection(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    reason: str = Field(min_length=1, max_length=1000)
    previous_id: int | None = None

class OCRBatch(BaseModel):
    start_page: StrictInt = Field(default=1, ge=1, le=100)

class CalendarInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    previous_id: int | None = None
    holidays: list[date] = Field(default_factory=list, max_length=3660)
    weekend: list[int] = Field(default_factory=lambda: [5, 6], max_length=6)

def mapping(connection, table, identifier, *, exclude=()):
    columns = [column for column in table.c if column.name not in exclude]
    row = connection.execute(select(*columns).where(table.c.id == identifier)).mappings().first()
    if row is None:
        raise HTTPException(404, "항목을 찾을 수 없습니다.")
    return dict(row)

def change(user, action, note="", evidence=""):
    return {"at": now(), "by": user["name"], "action": action, "note": note, "evidence": evidence}

def calendar_snapshot(record):
    return {"profile_id": record["id"], "name_key": record["name_key"],
            "version": f'{record["name"]} v{record["revision"]}',
            "weekend": record["weekend"], "holidays": record["holidays"]}

def checked(data, version, connection, item_id=None):
    data = dict(data)
    data.pop("revision", None)
    data["refs"] = citations(version["blocks"], data["refs"])
    rule = data["rule"]
    if data.get("calendar_id"):
        if rule["kind"] != "relative":
            raise ValueError("사건 상대일의 영업일과 휴일 조정에 달력을 적용할 수 있습니다.")
        data["calendar_profile"] = calendar_snapshot(mapping(connection, calendars, data["calendar_id"]))
        data["holidays"] = []
    else:
        data.pop("calendar_profile", None)
    if rule.get("kind") in ("fixed", "monthly"):
        value = rule.get("date") if rule["kind"] == "fixed" else rule.get("start")
        if value:
            day = date.fromisoformat(value)
            if not any(contains_date(day, ref["quote"]) for ref in data["refs"]):
                raise ValueError("선택한 인용문에서 연도가 포함된 시작일 또는 고정일을 확인하세요.")
            time_pattern = r"(?:(오전|오후)\s*)?(?:(\d{1,2}):(\d{2})|(\d{1,2})\s*시\s*(?:(\d{1,2})\s*분|(?!\d)))"
            times = set()
            cited_zones = set()
            for ref in data["refs"]:
                text = ref["quote"]
                if re.search(r"(?i)\b(?:UTC|GMT)\s*[+-]\s*\d|\d{1,2}:\d{2}\s*[+-]\d{2}:?\d{2}", text):
                    raise ValueError("UTC 오프셋으로 지정된 시각은 확인이 필요합니다.")
                if re.search(r"(?i)\d{1,2}:\d{2}Z\b", text):
                    cited_zones.add("UTC")
                for zone, aliases in ZONES.items():
                    for alias in aliases:
                        pattern = r"(?<![A-Za-z])" + re.escape(alias) + r"(?![A-Za-z])"
                        text, matches = re.subn(pattern, "", text, flags=re.IGNORECASE)
                        if matches:
                            cited_zones.add(zone)
                for match in re.finditer(time_pattern, ref["quote"]):
                    half, h1, m1, h2, m2 = match.groups()
                    hour, minute = int(h1 or h2), int(m1 or m2 or 0)
                    if half:
                        if not 1 <= hour <= 12:
                            raise ValueError("오전·오후 시각의 원문을 확인하세요.")
                        hour = hour % 12 + (12 if half == "오후" else 0)
                    times.add(f"{hour:02d}:{minute:02d}")
                if times and re.search(r"\d{1,2}:\d{2}:\d{2}|\b(?:GMT|PST|EST|CET|EDT|PDT|BST)\b|표준시", text, re.IGNORECASE):
                    raise ValueError("분 단위 시각과 원문의 시간대를 확인하세요.")
            local_time = rule.get("local_time")
            if times and (rule["kind"] != "fixed" or times != {local_time}):
                raise ValueError("인용문에서 한 가지 확정 시각을 확인하거나 기한 유형을 미정으로 선택하세요.")
            if local_time and not times:
                raise ValueError("선택한 인용문에서 마감 시각을 확인하세요.")
            if local_time:
                zone = rule.get("time_zone") or "Asia/Seoul"
                if zone not in ZONES or (cited_zones and cited_zones != {zone}) or (
                        not cited_zones and zone != "Asia/Seoul"):
                    raise ValueError("선택한 시간대가 원문에 명시된 시간대와 일치해야 합니다.")
                try:
                    resolve_time(day.isoformat(), local_time, zone).astimezone(SEOUL)
                except OverflowError as exc:
                    raise ValueError("시각 변환 결과가 지원 날짜 범위를 벗어납니다.") from exc
    if rule.get("local_time") and (rule["kind"] != "fixed" or not rule.get("date")):
        raise ValueError("확정 시각에는 원문에서 확인된 고정일이 필요합니다.")
    if rule.get("time_zone") and not rule.get("local_time"):
        raise ValueError("시간대를 사용하려면 원문 마감 시각을 입력하세요.")
    if rule["kind"] == "relative" and rule.get("event_policy") != "single":
        labels = rule.get("event_options", [])
        if len(set(labels)) != len(labels) or any(not label.strip() for label in labels):
            raise ValueError("복합 기준 사건은 이름을 입력하고 중복을 제거하세요.")
    if data.get("previous_id"):
        former = mapping(connection, obligations, data["previous_id"])
        prior = mapping(connection, versions, former["version_id"], exclude=("raw", "blocks"))
        own_predecessor = item_id is not None and former["state"] == "superseded" and any(
            event.get("replacement_id") == item_id for event in former["history"])
        if (prior["contract_id"] != version["contract_id"] or prior["number"] >= version["number"]
                or (former["state"] != "approved" and not own_predecessor)):
            raise ValueError("이전 버전의 승인 의무만 연결할 수 있습니다.")
    return data

def plan(data):
    holidays = sorted(set(data.get("holidays", [])))
    calendar = data.get("calendar_profile") or {
        **CALENDAR, "holidays": holidays,
        "version": CALENDAR["version"] + "-" + hashlib.sha256(str(holidays).encode()).hexdigest()[:12]}
    rule = data["rule"]
    condition = data["condition"].strip()
    exception = data.get("exception", "").strip()
    exception_status = data.get("exception_status", "unreviewed")
    anchors = required_events(rule)
    if exception and exception_status == "applies":
        dates, reason = [], "예외 적용으로 일정 미등록"
    elif exception and exception_status != "not_applicable":
        dates, reason = [], "예외 적용 여부 확인 필요"
    elif condition and not data.get("condition_confirmed") and condition not in anchors:
        dates, reason = [], "조건 충족 확인 필요"
    else:
        try:
            dates, reason = calculate(rule, data["events"], calendar)
        except OverflowError as exc:
            raise ValueError("계산 결과가 지원하는 날짜 범위를 벗어납니다.") from exc
    local_time = rule.get("local_time") if dates else None
    source = None
    if local_time:
        zone = rule.get("time_zone") or "Asia/Seoul"
        try:
            utc = resolve_time(dates[0], local_time, zone)
            seoul = utc.astimezone(SEOUL)
        except OverflowError as exc:
            raise ValueError("시각 변환 결과가 지원 날짜 범위를 벗어납니다.") from exc
        source = {"date": dates[0], "time": local_time, "zone": zone, "utc": utc.isoformat()}
        dates, local_time = [seoul.date().isoformat()], seoul.strftime("%H:%M")
    schedule_status = "published" if dates else "pending"
    if exception and exception_status == "applies":
        schedule_status = "exception_applies"
    return {"dates": dates, "explanation": reason, "calendar": calendar, "kind": rule["kind"],
            "local_time": local_time, "source_time": source, "schedule_status": schedule_status,
            "published": {key: data[key] for key in ("action", "assignee", "refs")}}

def required_events(rule):
    if rule["kind"] != "relative":
        return set()
    return ({rule.get("event")} if rule.get("event_policy", "single") == "single"
            else set(rule["event_options"]))


def occurrences(row):
    schedule = row["schedule"]
    dates = schedule.get("dates", [])
    kind = schedule.get("kind", row["data"]["rule"]["kind"])
    if kind != "monthly":
        return {}
    saved = schedule.get("occurrences")
    return ({day: saved.get(day, "todo") for day in dates} if saved is not None
            else dict.fromkeys(dates, row["progress"]))

def occurrence_summary(states):
    values = set(states.values())
    return next(iter(values)) if len(values) == 1 else "doing" if values else "todo"

def add_version(connection, identifier, filename, raw, blocks, state):
    sha = hashlib.sha256(raw).hexdigest()
    previous = connection.execute(select(versions.c.id).where(
        versions.c.contract_id == identifier, versions.c.sha == sha)).scalar()
    if previous:
        return previous
    number = connection.execute(select(func.max(versions.c.number)).where(
        versions.c.contract_id == identifier)).scalar() or 0
    result = connection.execute(versions.insert().values(
        contract_id=identifier, number=number + 1, filename=filename, raw=raw,
        sha=sha, blocks=blocks, state=state, created=now()))
    return result.inserted_primary_key[0]

def safe_filename(value):
    return re.sub(r"[\x00-\x1f\x7f]", "_", (value or "").replace("\\", "/").rsplit("/", 1)[-1])[:255]

async def upload(file):
    filename = safe_filename(file.filename)
    raw = await file.read(MAX_BYTES + 1)
    try:
        blocks, state = parse(filename, raw)
    except ImportError:
        raise HTTPException(503, "문서 처리 패키지를 설치하세요.")
    except (ValueError, OSError, zipfile.BadZipFile):
        raise
    except Exception as exc:
        raise ValueError("문서가 손상됐거나 읽을 수 없습니다.") from exc
    return filename, raw, blocks, state

async def upload_evidence(file):
    filename = safe_filename(file.filename)
    raw = await file.read(MAX_BYTES + 1)
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("증빙 파일은 1바이트 이상 8 MiB 이하여야 합니다.")
    suffix = Path(filename).suffix.lower()
    if suffix == ".txt" and b"\0" not in raw:
        raw.decode("utf-8-sig")
    elif (suffix == ".pdf" and raw.startswith(b"%PDF-") and b"%%EOF" in raw[-2048:]):
        pass
    elif (suffix == ".png" and raw.startswith(b"\x89PNG\r\n\x1a\n")
          or suffix in (".jpeg", ".jpg") and raw.startswith(b"\xff\xd8\xff")):
        from PIL import Image
        try:
            with Image.open(io.BytesIO(raw)) as image:
                if image.width * image.height > 25_000_000:
                    raise ValueError("이미지 증빙의 크기 한도를 넘었습니다.")
                image.verify()
        except (OSError, SyntaxError, Image.DecompressionBombError) as error:
            raise ValueError("읽을 수 없는 이미지 증빙입니다.") from error
    else:
        raise ValueError("증빙 파일은 PDF, PNG, JPEG 또는 UTF-8 TXT를 사용하세요.")
    return {"filename": filename, "raw": raw, "sha": hashlib.sha256(raw).hexdigest()}

def create_app(engine=None):
    engine = engine or configure()
    app = FastAPI(title="계약 의무 관리")
    app.add_middleware(RequestLimit)
    ocr_active = set()
    ocr_gate = Lock()

    @contextmanager
    def ocr_slot(identifier):
        with ocr_gate:
            if identifier in ocr_active:
                raise HTTPException(409, "이 문서의 OCR이 실행 중입니다. 완료 후 새로고침하세요.")
            if len(ocr_active) >= 2:
                raise HTTPException(503, "OCR 요청이 많습니다. 다른 문서의 인식이 끝난 뒤 다시 시도하세요.")
            ocr_active.add(identifier)
        try:
            yield
        finally:
            with ocr_gate:
                ocr_active.remove(identifier)

    @app.exception_handler(ValueError)
    @app.exception_handler(zipfile.BadZipFile)
    def invalid(_, error):
        detail = "입력 형식과 날짜를 확인하세요." if isinstance(error, (ValidationError, zipfile.BadZipFile)) else str(error)
        return JSONResponse({"detail": detail}, status_code=422)

    @app.exception_handler(RequestValidationError)
    def invalid_request(_, error):
        return JSONResponse({"detail": "필수 입력 값과 형식을 확인하세요."}, status_code=422)

    @app.post("/api/login")
    def sign_in(data: Credentials):
        with transaction(engine) as connection:
            return login(connection, data.name, data.password)

    @app.post("/api/logout")
    def sign_out(request: Request):
        from security import digest
        from store import sessions
        with transaction(engine) as connection:
            identity(connection, request)
            token = request.headers["authorization"][7:]
            connection.execute(sessions.delete().where(sessions.c.digest == digest(token)))
        return {"ok": True}

    @app.get("/api/contracts")
    def list_contracts(request: Request):
        with engine.connect() as connection:
            user = identity(connection, request)
            result = [dict(row) for row in connection.execute(select(contracts).where(scope(user))
                                                             .order_by(contracts.c.id.desc())).mappings()]
            pending = connection.execute(select(versions.c.contract_id, func.count()).join(
                obligations, obligations.c.version_id == versions.c.id).join(
                contracts, versions.c.contract_id == contracts.c.id).where(
                scope(user), obligations.c.state.in_(("candidate", "review"))).group_by(
                versions.c.contract_id)).all()
            due = {}
            for entry in agenda(connection, user):
                if entry["date"] and entry["progress"] != "done" and entry["status"] != "기한 초과":
                    due.setdefault(entry["contract_id"], entry["date"])
            counts = dict(pending)
            approved = select(obligations, versions.c.contract_id).join(
                versions, obligations.c.version_id == versions.c.id).join(
                contracts, versions.c.contract_id == contracts.c.id).where(
                scope(user), obligations.c.state == "approved", obligations.c.progress != "done")
            rows = list(connection.execute(approved).mappings())
            blocks = {identifier: {block["id"]: block for block in entries}
                      for identifier, entries in connection.execute(select(versions.c.id, versions.c.blocks).where(
                          versions.c.id.in_(approved.with_only_columns(obligations.c.version_id))))}
            ocr_pending = {}
            for row in rows:
                if ocr_review_context(row, blocks[row["version_id"]])[0]:
                    identifier = row["contract_id"]
                    ocr_pending[identifier] = ocr_pending.get(identifier, 0) + 1
            return [{**row, "pending": counts.get(row["id"], 0) + ocr_pending.get(row["id"], 0),
                     "ocr_pending": ocr_pending.get(row["id"], 0), "next_due": due.get(row["id"])}
                    for row in result]

    @app.get("/api/admin/users")
    def accounts(request: Request):
        with engine.connect() as connection:
            require_role(identity(connection, request))
            return [dict(row) for row in connection.execute(
                select(users.c.id, users.c.name, users.c.role).order_by(users.c.name)).mappings()]

    @app.get("/api/calendars")
    def list_calendars(request: Request):
        with engine.connect() as connection:
            identity(connection, request)
            return [dict(row) for row in connection.execute(select(calendars).order_by(
                calendars.c.name_key, calendars.c.revision.desc())).mappings()]

    @app.post("/api/admin/calendars")
    def create_calendar(data: CalendarInput, request: Request):
        name = data.name.strip()
        key = " ".join(name.casefold().split())
        weekend = sorted(set(data.weekend))
        holidays = sorted({day.isoformat() for day in data.holidays})
        if not key or len(key) > 160 or any(day < 0 or day > 6 for day in weekend):
            raise ValueError("달력 이름과 휴무 요일을 확인하세요.")
        try:
            with transaction(engine) as connection:
                require_role(identity(connection, request))
                latest = connection.execute(select(calendars).where(calendars.c.name_key == key).order_by(
                    calendars.c.revision.desc()).limit(1).with_for_update()).mappings().first()
                if (latest["id"] if latest else None) != data.previous_id:
                    raise HTTPException(409, "달력의 최신 버전을 선택한 뒤 변경하세요.")
                if latest and latest["weekend"] == weekend and latest["holidays"] == holidays:
                    raise ValueError("변경된 휴무 요일이나 공휴일을 지정하세요.")
                revision = latest["revision"] + 1 if latest else 1
                created = connection.execute(calendars.insert().values(
                    name=name, name_key=key, revision=revision, weekend=weekend, holidays=holidays, created=now()))
                return mapping(connection, calendars, created.inserted_primary_key[0])
        except IntegrityError as error:
            raise HTTPException(409, "다른 달력 변경이 먼저 저장됐습니다.") from error

    @app.get("/api/admin/calendars/{identifier}/impact")
    def calendar_impact(identifier: int, request: Request):
        with engine.connect() as connection:
            require_role(identity(connection, request))
            profile = calendar_snapshot(mapping(connection, calendars, identifier))
            query = select(obligations, versions.c.contract_id, contracts.c.info).join(
                versions, obligations.c.version_id == versions.c.id).join(
                contracts, versions.c.contract_id == contracts.c.id).where(obligations.c.state == "approved")
            items = []
            for row in connection.execute(query).mappings():
                published = row["schedule"].get("calendar", {})
                if (published.get("name_key") != profile["name_key"] or published.get("profile_id") == identifier
                        or row["progress"] == "done"):
                    continue
                candidate = plan({**row["data"], "calendar_profile": profile})
                if candidate["dates"] != row["schedule"]["dates"]:
                    items.append({"id": row["id"], "version_id": row["version_id"], "contract_id": row["contract_id"],
                                  "title": row["info"]["title"], "action": row["data"]["action"],
                                  "before": row["schedule"]["dates"], "after": candidate["dates"]})
            return {"calendar": profile["version"], "items": items}

    @app.get("/api/admin/activity")
    def activity(request: Request):
        with engine.connect() as connection:
            require_role(identity(connection, request))
            runs = connection.execute(select(jobs.c.id, jobs.c.state, jobs.c.details, versions.c.number,
                contracts.c.info).join(versions, jobs.c.version_id == versions.c.id).join(
                contracts, versions.c.contract_id == contracts.c.id).order_by(jobs.c.id.desc()).limit(30)).mappings()
            summaries = [{"id": row["id"], "title": row["info"]["title"], "version": row["number"],
                          "state": row["state"], "model": row["details"].get("model", ""),
                          "error": row["details"].get("error", "")} for row in runs]
        folder = Path(__file__).with_name("evaluation")
        names = ("qwen-v4-heldout.json", "qwen-v3-heldout.json", "qwen-heldout.json", "smoke.json")
        report = next((folder / name for name in names if (folder / name).is_file()), folder / "smoke.json")
        scores = None
        if report.is_file():
            try:
                snapshot = json.loads(report.read_text(encoding="utf-8"))
                scores = {"count": snapshot["splits"]["test"], "device": snapshot.get("device", "cpu"),
                          "base": snapshot["extraction"]["base"]["metrics"]["obligation"]["f1"],
                          "lora": snapshot["extraction"]["lora"]["metrics"]["obligation"]["f1"]}
            except (OSError, KeyError, ValueError, TypeError):
                pass
        return {"analyses": summaries, "evaluation": scores, "calendar": CALENDAR}

    @app.post("/api/admin/users")
    def add_account(data: AccountInput, request: Request):
        with transaction(engine) as connection:
            require_role(identity(connection, request))
            if not data.name.strip() or data.name != data.name.strip():
                raise ValueError("앞뒤 공백 없이 계정명을 입력하세요.")
            if connection.execute(select(users.c.id).where(users.c.name == data.name)).scalar():
                raise HTTPException(409, "같은 이름의 계정이 있습니다.")
            value = connection.execute(users.insert().values(
                name=data.name, password=password_hash(data.password), role=data.role))
            return {"id": value.inserted_primary_key[0]}

    @app.put("/api/admin/contracts/{identifier}/access/{member}")
    @app.delete("/api/admin/contracts/{identifier}/access/{member}")
    def membership(identifier: int, member: int, request: Request):
        with transaction(engine) as connection:
            admin = identity(connection, request)
            require_role(admin)
            contract = require_contract(connection, admin, identifier, lock=True)
            user = mapping(connection, users, member)
            if user["role"] == "admin" or member == contract["owner"]:
                raise HTTPException(409, "관리자와 계약 소유자는 기본 접근 권한을 가집니다.")
            criteria = (access.c.contract_id == identifier) & (access.c.user_id == member)
            if request.method == "DELETE":
                connection.execute(access.delete().where(criteria))
            elif not connection.execute(select(access.c.id).where(criteria)).scalar():
                connection.execute(access.insert().values(contract_id=identifier, user_id=member))
            return {"ok": True}

    @app.get("/api/admin/contracts/{identifier}/access")
    def members(identifier: int, request: Request):
        with engine.connect() as connection:
            admin = identity(connection, request)
            require_role(admin)
            contract = require_contract(connection, admin, identifier)
            return {"owner": contract["owner"], "members": list(connection.execute(
                select(access.c.user_id).where(access.c.contract_id == identifier)).scalars())}

    @app.post("/api/contracts")
    async def register(request: Request, info: str = Form(), file: UploadFile = File()):
        with engine.connect() as connection:
            require_role(identity(connection, request), "reviewer")
        data = ContractInfo.model_validate_json(info)
        if data.start and data.end and data.start > data.end:
            raise ValueError("종료일을 시작일 이후로 입력하세요.")
        args = await upload(file)
        with transaction(engine) as connection:
            user = identity(connection, request)
            require_role(user, "reviewer")
            identifier = connection.execute(contracts.insert().values(
                owner=user["id"], info=data.model_dump(mode="json"), created=now())).inserted_primary_key[0]
            return {"id": identifier, "version": add_version(connection, identifier, *args)}

    @app.get("/api/contracts/{identifier}")
    def detail(identifier: int, request: Request):
        with engine.connect() as connection:
            contract = require_contract(connection, identity(connection, request), identifier)
            columns = [column for column in versions.c if column.name != "raw"]
            rows = connection.execute(select(*columns).where(versions.c.contract_id == identifier)
                                      .order_by(versions.c.number.desc())).mappings()
            result = []
            for row in rows:
                items = connection.execute(select(obligations).where(
                    obligations.c.version_id == row["id"]).order_by(obligations.c.id)).mappings()
                job = connection.execute(select(jobs).where(jobs.c.version_id == row["id"])).mappings().first()
                links = ClauseLinks(row["blocks"])
                result.append({**row, "obligations": [summarize_obligation(item, links) for item in items],
                               "job": dict(job) if job else None})
            return {**contract, "versions": result}

    def version_for(connection, request, identifier, mutate=False, *, include_raw=False):
        user = identity(connection, request)
        contract_id = connection.scalar(select(versions.c.contract_id).where(versions.c.id == identifier))
        if not contract_id:
            raise HTTPException(404, "문서 버전을 찾을 수 없습니다.")
        require_contract(connection, user, contract_id, lock=mutate)
        version = mapping(connection, versions, identifier, exclude=() if include_raw else ("raw",))
        return user, version

    @app.post("/api/contracts/{identifier}/versions")
    async def new_version(identifier: int, request: Request, file: UploadFile = File(), ocr: bool = Form(False)):
        with engine.connect() as connection:
            user = identity(connection, request)
            require_role(user, "reviewer")
            require_contract(connection, user, identifier)
        args = await upload(file)
        if ocr:
            filename, raw, blocks, state = args
            if not filename.lower().endswith(".pdf") or state != "parsed":
                raise ValueError("별도 OCR 처리본은 모든 페이지에 읽을 수 있는 텍스트가 있는 PDF여야 합니다.")
            imported = [{**block,"source":"ocr","engine":"imported","language":""} for block in blocks]
            args = (filename, raw, imported, "parsed_ocr")
        with transaction(engine) as connection:
            user = identity(connection, request)
            require_role(user, "reviewer")
            require_contract(connection, user, identifier, lock=True)
            return {"version": add_version(connection, identifier, *args)}

    @app.get("/api/versions/{identifier}/comparison")
    def compare_version(identifier: int, request: Request):
        from version_diff import compare_blocks
        with engine.connect() as connection:
            _, version = version_for(connection, request, identifier)
            older = connection.execute(select(versions.c.id, versions.c.number, versions.c.blocks).where(
                versions.c.contract_id == version["contract_id"],
                versions.c.number < version["number"]).order_by(versions.c.number.desc()).limit(1)).mappings().first()
            if not older:
                return {"previous": None, "ops": []}
            return {"previous": {"id": older["id"], "number": older["number"]},
                    "ops": compare_blocks(older["blocks"], version["blocks"])}

    @app.get("/api/versions/{identifier}/original")
    def original(identifier: int, request: Request):
        from urllib.parse import quote
        with engine.connect() as connection:
            _, version = version_for(connection, request, identifier, include_raw=True)
            return Response(version["raw"], media_type="application/octet-stream", headers={
                "Content-Disposition": "attachment; filename*=UTF-8''" + quote(version["filename"]),
                "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})

    @app.post("/api/versions/{identifier}/ocr")
    def run_ocr(identifier: int, request: Request, data: OCRBatch | None = None):
        from subprocess import SubprocessError
        from ocr import executable, recognize

        with engine.connect() as connection:
            user, version = version_for(connection, request, identifier, include_raw=True)
            require_role(user, "reviewer")
            if version["state"] == "parsed_ocr":
                return {"state": "parsed_ocr", "unresolved_pages": []}
            if version["state"] != "ocr_required":
                raise HTTPException(409, "OCR이 필요한 PDF 버전만 처리할 수 있습니다.")
        tool = executable()
        if not tool:
            raise HTTPException(503, "서버에 Tesseract와 한국어 언어팩을 설정하세요.")
        with ocr_slot(identifier):
            try:
                blocks, unresolved, blank_pages = recognize(version["raw"], version["blocks"], tool,
                                                            start_page=data.start_page if data else 1)
            except (OSError, SubprocessError) as error:
                raise HTTPException(502, "OCR 실행에 실패했습니다. 실행 경로, 언어팩 및 처리 시간 한도를 확인하세요.") from error
            if not blocks and not unresolved:
                raise ValueError("PDF가 흰색 빈 페이지로만 구성되어 있습니다. 읽을 내용이 있는 원본을 확인하세요.")
            with transaction(engine) as connection:
                user, current = version_for(connection, request, identifier, True)
                require_role(user, "reviewer")
                if current["state"] == "parsed_ocr":
                    return {"state": "parsed_ocr", "unresolved_pages": []}
                if current["blocks"] != version["blocks"]:
                    raise HTTPException(409, "다른 OCR 결과가 저장됐습니다. 다시 확인하세요.")
                state = "ocr_required" if unresolved else "parsed_ocr"
                connection.execute(versions.update().where(versions.c.id == identifier)
                                   .values(blocks=blocks, state=state))
            return {"state": state, "unresolved_pages": unresolved, "blank_pages": blank_pages}

    @app.get("/api/versions/{identifier}/regions/{block_id}")
    def pdf_region(identifier: int, block_id: int, request: Request):
        import pdfplumber
        with engine.connect() as connection:
            _, version = version_for(connection, request, identifier, include_raw=True)
            block = next((b for b in version["blocks"] if b["id"] == block_id and b["box"]), None)
            if not block:
                raise HTTPException(404, "원문 문장 영역이 없습니다.")
        with pdfplumber.open(io.BytesIO(version["raw"])) as pdf:
            page = pdf.pages[block["page"] - 1]
            x0, top, x1, bottom = block["box"]
            bounds = (max(page.bbox[0], x0 - 15), max(page.bbox[1], top - 14),
                      min(page.bbox[2], x1 + 15), min(page.bbox[3], bottom + 14))
            if bounds[2] - bounds[0] > 1500 or bounds[3] - bounds[1] > 400:
                raise HTTPException(422, "미리보기 크기 제한을 넘었습니다.")
            image = page.crop(bounds).to_image(resolution=160 if block.get("source") == "ocr" else 108)
            image.draw_rect(block["box"], fill=(218, 247, 218, 85), stroke="#277a57")
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
        return Response(buffer.getvalue(), media_type="image/png", headers={"Cache-Control":"no-store"})

    @app.post("/api/versions/{identifier}/ocr/{block_id}/corrections")
    def correct_ocr(identifier: int, block_id: int, data: OCRCorrection, request: Request):
        corrected, reason = data.text.strip(), data.reason.strip()
        if not corrected or not reason:
            raise ValueError("보정한 텍스트와 원본 대조 사유를 입력하세요.")
        with transaction(engine) as connection:
            user, version = version_for(connection, request, identifier, True)
            require_role(user, "reviewer")
            block = next((block for block in version["blocks"] if block["id"] == block_id), None)
            if not block or block.get("source") != "ocr":
                raise HTTPException(404, "보정할 OCR 인식 문단이 없습니다.")
            history = block.get("corrections", [])
            prior = history[-1] if history else None
            previous_id = prior["id"] if prior else None
            if prior and data.previous_id == (history[-2]["id"] if len(history) > 1 else None) and (
                    corrected, reason, user["name"]) == (prior["text"], prior["reason"], prior["by"]):
                return prior
            if previous_id != data.previous_id:
                raise HTTPException(409, "다른 원문 보정이 저장됐습니다. 새로고침 후 비교하세요.")
            if corrected == (prior["text"] if prior else block["text"]):
                raise ValueError("변경된 보정 텍스트를 입력하세요.")
            if len(history) >= 20:
                raise ValueError("문단별 보정 기록은 20건까지 저장할 수 있습니다.")
            record = {"id": (previous_id or 0) + 1, "text": corrected, "reason": reason,
                      "at": now(), "by": user["name"]}
            revised = [{**item, "corrections": [*history, record]} if item["id"] == block_id else item
                       for item in version["blocks"]]
            connection.execute(versions.update().where(versions.c.id == identifier).values(blocks=revised))
            return record

    @app.post("/api/versions/{identifier}/obligations")
    def draft(identifier: int, data: Draft, request: Request):
        key = request.headers.get("Idempotency-Key")
        if key is not None and not re.fullmatch(r"[A-Za-z0-9_-]{20,80}", key):
            raise ValueError("등록 요청 식별자 형식을 확인하세요.")
        with transaction(engine) as connection:
            user, version = version_for(connection, request, identifier, True)
            require_role(user, "reviewer")
            payload = data.model_dump(mode="json")
            audit = change(user, "수동 등록")
            if key:
                signature = hashlib.sha256(f"{user['id']}:{identifier}:{key}".encode()).hexdigest()
                content = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
                for previous in connection.execute(select(obligations.c.id, obligations.c.history).where(
                        obligations.c.version_id == identifier)).mappings():
                    registration = previous["history"][0]
                    if registration.get("request_signature") == signature:
                        if registration.get("request_content") != content:
                            raise HTTPException(409, "이미 다른 내용으로 등록한 요청입니다. 저장된 의무를 확인하세요.")
                        return {"id": previous["id"]}
                audit.update(request_signature=signature, request_content=content)
            document = checked(payload, version, connection)
            return {"id": connection.execute(obligations.insert().values(
                version_id=identifier, state="candidate", progress="todo", data=document,
                schedule={}, history=[audit], revision=1)).inserted_primary_key[0]}

    @app.post("/api/versions/{identifier}/obligations/preview")
    def preview_obligation(identifier: int, data: Draft, request: Request):
        with engine.connect() as connection:
            user, version = version_for(connection, request, identifier)
            require_role(user, "reviewer")
            # An already archived predecessor may remain linked to this item.
            standalone = {**data.model_dump(mode="json"), "previous_id": None}
            return plan(checked(standalone, version, connection))

    def obligation_for(connection, request, identifier):
        row = mapping(connection, obligations, identifier)
        user, version = version_for(connection, request, row["version_id"], True)
        return user, version, mapping(connection, obligations, identifier)

    def update(connection, row, revision, audit, **values):
        if revision != row["revision"]:
            raise HTTPException(409, "다른 변경 사항이 있습니다. 새로고침한 후 다시 시도하세요.")
        saved = {**values, "history": [*row["history"], audit], "revision": revision + 1}
        connection.execute(obligations.update().where(obligations.c.id == row["id"]).values(**saved))
        return {**row, **saved}

    @app.put("/api/obligations/{identifier}")
    def edit(identifier: int, data: Edit, request: Request):
        with transaction(engine) as connection:
            user, version, row = obligation_for(connection, request, identifier)
            require_role(user, "reviewer")
            if row["state"] in ("retired", "superseded"):
                raise HTTPException(409, "종료된 의무는 변경 이력에서 확인하세요.")
            if row["progress"] == "done":
                raise HTTPException(409, "완료한 의무는 다시 연 후 수정하세요.")
            document = checked(data.model_dump(mode="json"), version, connection, item_id=identifier)
            document.update({key: row["data"][key] for key in ("source", "model", "prompt") if key in row["data"]})
            previous = row["schedule"]
            if previous:
                published = previous.get("published", {})
                previous = {**previous, "kind": previous.get("kind", row["data"]["rule"]["kind"]),
                            "published": {key: published.get(key, row["data"][key])
                                          for key in ("action", "assignee", "refs")}}
            preview = plan(document)
            audit = change(user, "수정 및 재검토", data.reason)
            audit["schedule_before"] = previous.get("dates", [])
            audit["schedule_proposed"] = preview["dates"]
            audit["changes"] = {key: {"before": row["data"].get(key), "after": value}
                                for key, value in document.items() if row["data"].get(key) != value}
            return update(connection, row, data.revision, audit, data=document,
                          state="review", schedule=previous)

    @app.post("/api/obligations/{identifier}/review")
    def review(identifier: int, data: Transition, request: Request):
        with transaction(engine) as connection:
            user, version, row = obligation_for(connection, request, identifier)
            require_role(user, "reviewer")
            ocr_updates, ocr_versions = ocr_review_context(row, version["blocks"])
            requires_ocr_review = data.state == "approved" and bool(ocr_updates)
            if data.state == "approved" and (
                    (requires_ocr_review and data.ocr_review_versions != ocr_versions)
                    or (data.ocr_review_versions and data.ocr_review_versions != ocr_versions)):
                raise HTTPException(409, "최근 OCR 보정 번호와 저장된 근거를 대조하세요. 보정이 바뀌었다면 새로고침 후 다시 확인하세요.")
            former = None
            if data.replace_previous:
                if data.state != "approved" or not row["data"].get("previous_id"):
                    raise HTTPException(409, "이전 버전 의무를 연결한 새 의무를 승인할 때만 대체할 수 있습니다.")
                former = mapping(connection, obligations, row["data"]["previous_id"])
                checked(row["data"], version, connection, item_id=identifier)
                if former["state"] == "superseded":
                    former = None
                elif (row["data"].get("exception", "").strip()
                      and row["data"].get("exception_status", "unreviewed") == "unreviewed"):
                    raise HTTPException(409, "새 의무의 예외 적용 여부를 확인한 뒤 이전 일정을 대체하세요.")
            if row["state"] == data.state and not former and not requires_ocr_review:
                prior_event = row["history"][-1]
                same_request = (data.revision == row["revision"] - 1 and prior_event["action"] == data.state
                                and prior_event["note"] == data.note and prior_event["by"] == user["name"]
                                and bool(prior_event.get("replace_previous_requested", prior_event.get("previous_id"))) == data.replace_previous
                                and bool(prior_event.get("ocr_numbers_checked")) == data.confirm_ocr_numbers
                                and {int(key): value for key, value in prior_event.get("ocr_review_request_versions",
                                     prior_event.get("ocr_review_versions", {})).items()} == data.ocr_review_versions
                                and bool(prior_event.get("clause_qualifiers_checked")) == data.confirm_clause_qualifiers)
                if data.revision == row["revision"] or same_request:
                    return row
            if row["state"] in ("retired", "superseded"):
                raise HTTPException(409, "종료된 의무는 변경 이력에서 확인하세요.")
            if data.state == "retired" and (not row["schedule"] or row["state"] not in ("approved", "review")):
                raise HTTPException(409, "게시된 일정이 있는 승인 의무만 종료할 수 있습니다.")
            if row["progress"] == "done" and data.state != "retired":
                raise HTTPException(409, "완료한 의무는 다시 연 후 검토하세요.")
            qualifier_candidates = []
            if data.state == "approved":
                links = ClauseLinks(version["blocks"])
                qualifier_candidates = links.candidates(row["data"]["refs"])
                if not data.confirm_clause_qualifiers and qualifier_reasons(row["data"], links, qualifier_candidates):
                    raise HTTPException(409, "연결된 원문과 관련 조항에서 조건·예외의 적용 여부를 확인한 뒤 승인하세요.")
            schedule = (plan(row["data"]) if data.state == "approved"
                        else row["schedule"] if data.state in ("review", "retired") else {})
            if (data.state == "approved" and schedule.get("dates") and not data.confirm_ocr_numbers
                    and any(ref.get("source") in ("ocr", "ocr_corrected") for ref in row["data"]["refs"])):
                raise HTTPException(409, "원본 PDF에서 OCR 인식 날짜와 숫자를 확인한 뒤 승인하세요.")
            progress = row["progress"]
            if data.state == "approved" and schedule["kind"] == "monthly":
                previous = {event["occurrence"]: event["action"] for event in row["history"]
                            if event.get("kind") == "progress" and event.get("occurrence")}
                previous.update(occurrences(row))
                schedule["occurrences"] = {day: previous.get(day, "todo") for day in schedule["dates"]}
                progress = occurrence_summary(schedule["occurrences"])
            audit = change(user, data.state, data.note)
            if data.replace_previous:
                audit["replace_previous_requested"] = True
            if data.state == "approved" and data.confirm_ocr_numbers:
                audit["ocr_numbers_checked"] = True
            if data.state == "approved" and ocr_versions:
                # With no pending change, an approval that replaces an older version
                # must retain the confirmation already made on this approved item.
                # Keep the request separately so an omitted map is still retryable.
                audit["ocr_review_versions"] = ocr_versions
                audit["ocr_review_request_versions"] = data.ocr_review_versions
                audit["ocr_review_details"] = ocr_updates
                pending_ids = {entry["id"] for entry in ocr_updates}
                carried = {key: value for key, value in ocr_versions.items() if key not in pending_ids}
                if carried:
                    audit["ocr_review_carried_versions"] = carried
            if data.state == "approved" and data.confirm_clause_qualifiers:
                audit["clause_qualifiers_checked"] = True
                if qualifier_candidates:
                    audit["unlinked_clause_candidates"] = [candidate["id"] for candidate in qualifier_candidates]
                    audit["unlinked_clause_candidate_details"] = qualifier_candidates
            if former:
                audit["previous_id"] = former["id"]
                update(connection, former, former["revision"],
                       {**change(user, "superseded", data.note), "replacement_id": identifier},
                       state="superseded")
            return update(connection, row, data.revision, audit, state=data.state, schedule=schedule, progress=progress)

    def permit_progress(user, row):
        require_role(user, "reviewer", "assignee")
        if user["role"] == "assignee" and row["data"].get("assignee") != user["name"]:
            raise HTTPException(403, "내부 담당자에게만 이행 기록 권한이 있습니다.")
        if row["state"] != "approved":
            raise HTTPException(409, "승인 후 이행을 기록할 수 있습니다.")

    def save_progress(identifier, data, request, attachment=None):
        with transaction(engine) as connection:
            user, version, row = obligation_for(connection, request, identifier)
            permit_progress(user, row)
            if data.state == "done" and not (data.evidence.strip() or attachment):
                raise ValueError("완료 증빙을 입력하세요.")
            day = data.occurrence.isoformat() if data.occurrence else None
            days = occurrences(row)
            if (days and day not in days) or (not days and day):
                raise ValueError("승인 일정에 있는 반복 회차를 선택하세요.")
            digest = attachment["sha"] if attachment else None
            last = row["history"][-1]
            if (data.revision == row["revision"] - 1 and last.get("kind") == "progress"
                    and last["action"] == data.state and last["note"] == data.note
                    and last["evidence"] == data.evidence and last.get("occurrence") == day
                    and last.get("attachment", {}).get("sha") == digest and last["by"] == user["name"]):
                return row
            audit = {**change(user, data.state, data.note, data.evidence), "kind": "progress", "occurrence": day}
            if data.state == "done" and ocr_review_context(row, version["blocks"])[0]:
                raise HTTPException(409, "최근 OCR 보정과 저장된 근거를 검토자가 대조·확인한 뒤 완료를 기록하세요.")
            if attachment:
                if data.revision != row["revision"]:
                    raise HTTPException(409, "다른 변경 사항이 있습니다. 새로고침한 후 다시 시도하세요.")
                attachment_id = connection.execute(evidence_files.insert().values(
                    obligation_id=identifier, created=now(), **attachment)).inserted_primary_key[0]
                audit["attachment"] = {"id": attachment_id, "filename": attachment["filename"], "sha": digest}
            if days:
                days[day] = data.state
                return update(connection, row, data.revision, audit, progress=occurrence_summary(days),
                              schedule={**row["schedule"], "occurrences": days})
            return update(connection, row, data.revision, audit, progress=data.state)

    @app.post("/api/obligations/{identifier}/progress")
    def progress(identifier: int, data: Progress, request: Request):
        return save_progress(identifier, data, request)

    @app.post("/api/obligations/{identifier}/progress-with-file")
    async def progress_with_file(identifier: int, request: Request, info: str = Form(), file: UploadFile = File()):
        from starlette.concurrency import run_in_threadpool
        with engine.connect() as connection:
            row = mapping(connection, obligations, identifier)
            user, _ = version_for(connection, request, row["version_id"])
            permit_progress(user, row)
        data = Progress.model_validate_json(info)
        return await run_in_threadpool(save_progress, identifier, data, request, await upload_evidence(file))

    @app.get("/api/obligations/{identifier}/evidence/{attachment_id}")
    def evidence_download(identifier: int, attachment_id: int, request: Request):
        from urllib.parse import quote
        with engine.connect() as connection:
            row = mapping(connection, obligations, identifier)
            version_for(connection, request, row["version_id"])
            attachment = connection.execute(select(evidence_files).where(
                evidence_files.c.id == attachment_id, evidence_files.c.obligation_id == identifier)).mappings().first()
            if not attachment:
                raise HTTPException(404, "해당 증빙을 찾을 수 없습니다.")
            return Response(attachment["raw"], media_type="application/octet-stream", headers={
                "Content-Disposition": "attachment; filename*=UTF-8''" + quote(attachment["filename"]),
                "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})

    def agenda(connection, user):
        query = select(obligations, versions.c.number, contracts.c.info, contracts.c.id.label("contract_id")).join(
            versions, obligations.c.version_id == versions.c.id).join(
            contracts, versions.c.contract_id == contracts.c.id).where(
            scope(user), obligations.c.state.in_(("approved", "review")))
        current = datetime.now(SEOUL)
        today = current.date().isoformat()
        upcoming = (date.fromisoformat(today) + timedelta(days=7)).isoformat()
        result = []
        for row in connection.execute(query).mappings():
            if "dates" not in row["schedule"]:
                continue
            published = row["schedule"].get("published", row["data"])
            local_time = row["schedule"].get("local_time")
            by_date = occurrences(row)
            for day in row["schedule"]["dates"] or [None]:
                progress = by_date.get(day, row["progress"])
                status = "기한 미정" if day is None else "확정일"
                if row["schedule"].get("schedule_status") == "exception_applies":
                    status = "예외로 일정 제외"
                if day and progress != "done":
                    if day < today or (day == today and local_time and local_time < current.strftime("%H:%M")):
                        status = "기한 초과"
                    elif day == today:
                        status = "오늘 마감"
                    elif day <= upcoming:
                        status = "7일 이내"
                result.append({"id": row["id"], "title": row["info"]["title"], "version": row["number"],
                               "contract_id": row["contract_id"], "version_id": row["version_id"],
                               "action": published["action"], "assignee": published["assignee"],
                               "date": day, "local_time": local_time, "status": status, "progress": progress,
                               "utc": (row["schedule"].get("source_time") or {}).get("utc"),
                               "explanation": row["schedule"]["explanation"]})
        return sorted(result, key=lambda item: (item["date"] is None, item["date"] or "", item["id"]))

    @app.get("/api/agenda")
    def get_agenda(request: Request):
        with engine.connect() as connection:
            return agenda(connection, identity(connection, request))

    @app.get("/api/review-queue")
    def review_queue(request: Request):
        with engine.connect() as connection:
            user = identity(connection, request)
            result = []
            targets = select(obligations, versions.c.number, contracts.c.id.label("contract_id"), contracts.c.info).join(
                versions, obligations.c.version_id == versions.c.id).join(
                contracts, versions.c.contract_id == contracts.c.id).where(
                scope(user), obligations.c.state.in_(("candidate", "review", "approved")),
                obligations.c.progress != "done")
            rows = [dict(row) for row in connection.execute(targets).mappings()]
            by_obligation = {}
            target_versions = targets.with_only_columns(obligations.c.version_id)
            version_blocks = {identifier: {block["id"]: block for block in blocks} for identifier, blocks in connection.execute(
                select(versions.c.id, versions.c.blocks).where(versions.c.id.in_(target_versions)))}
            pending_versions = {row["version_id"] for row in rows if row["state"] in ("candidate", "review")}
            version_links = {identifier: ClauseLinks(list(blocks.values())) for identifier, blocks in version_blocks.items()
                             if identifier in pending_versions}
            for row in rows:
                data = row["data"]
                if data["party"].strip() and data["rule"]["kind"] == "fixed" and data["rule"].get("date"):
                    key = (row["version_id"], data["party"].strip(), data["action"].strip())
                    by_obligation.setdefault(key, set()).add(data["rule"]["date"])
            for row in rows:
                data = row["data"]
                reasons = []
                review_types = []
                if row["state"] in ("candidate", "review"):
                    reasons.append("승인 대기")
                    if links := version_links.get(row["version_id"]):
                        qualifiers = qualifier_reasons(data, links, links.candidates(data["refs"]))
                        if qualifiers:
                            reasons.extend(qualifiers)
                            review_types.append("qualifier")
                    if data["rule"]["kind"] == "unknown":
                        review_types.append("deadline")
                        reasons.append("기한 정책 확인")
                    elif required_events(data["rule"]) - data["events"].keys():
                        review_types.append("deadline")
                        reasons.append("선행 사건 발생일 확인")
                    if (data["rule"]["kind"] != "unknown"
                            and any(ref.get("source") in ("ocr", "ocr_corrected") for ref in data["refs"])):
                        review_types.append("ocr")
                        reasons.append("원본 PDF의 날짜·숫자 대조")
                    if note := data.get("reason", "").strip():
                        reasons.append(note)
                elif not row["schedule"].get("dates") and not (
                        data.get("exception", "").strip() and data.get("exception_status") == "applies"):
                    reasons.extend(("기한 미정", row["schedule"].get("explanation", "기한 정책 확인 필요")))
                    review_types.append("deadline")
                    if data.get("condition") or data.get("exception"):
                        review_types.append("qualifier")
                elif data.get("exception", "").strip() and data.get("exception_status", "unreviewed") == "unreviewed":
                    reasons.append("기존 승인 일정의 예외 적용 여부 확인")
                    review_types.append("qualifier")
                ocr_updates, _ = ocr_review_context(row, version_blocks[row["version_id"]])
                if ocr_updates:
                    if "ocr" not in review_types:
                        review_types.append("ocr")
                    reasons.extend(f"근거 이후 OCR 보정 갱신 · 문단 {entry['id']}" for entry in ocr_updates)
                if not data["party"].strip():
                    reasons.append("의무 주체 확인")
                if not data["assignee"].strip():
                    reasons.append("내부 담당자 미지정")
                candidate_key = (row["version_id"], data["party"].strip(), data["action"].strip())
                if len(by_obligation.get(candidate_key, ())) > 1:
                    reasons.append("같은 의무에 서로 다른 고정일 후보")
                if reasons:
                    result.append({"key": f"obligation-{row['id']}", "contract_id": row["contract_id"],
                                   "version_id": row["version_id"], "version":row["number"], "id": row["id"],
                                   "title": row["info"]["title"], "action": data["action"], "reasons": reasons,
                                   "state": row["state"], "review_types": review_types})
            pending_jobs = select(jobs, versions.c.number, contracts.c.id.label("contract_id"), contracts.c.info).join(
                versions, jobs.c.version_id == versions.c.id).join(
                contracts, versions.c.contract_id == contracts.c.id).where(scope(user), jobs.c.state == "waiting")
            for row in connection.execute(pending_jobs).mappings():
                errors = row["details"].get("issue_count", 0)
                reasons = ["분석 완료 확인"]
                if errors:
                    reasons.append(f"분석에서 누락된 범위 {errors}건")
                result.append({"key":f"job-{row['id']}", "contract_id": row["contract_id"],
                               "version_id": row["version_id"], "version":row["number"], "id":None,
                               "title":row["info"]["title"], "action":"모델 분석 검토", "reasons":reasons,
                               "state":"waiting", "review_types":["analysis"]})
            return sorted(result, key=lambda item: (item["title"], -item["version"], item["key"]))

    @app.get("/api/agenda.ics")
    def ics(request: Request):
        with engine.connect() as connection:
            rows = agenda(connection, identity(connection, request))
        return Response(render_schedule(rows), media_type="text/calendar", headers={
            "Content-Disposition": "attachment; filename=obligations.ics", "Cache-Control":"no-store"})

    from ai_routes import register_ai
    register_ai(app, engine, version_for, checked, change)
    dist = Path(__file__).with_name("dist")
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
    return app

app = create_app()

