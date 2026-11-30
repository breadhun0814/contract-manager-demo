"""RFC 5545 calendar for published and unfinished schedule entries."""
from datetime import datetime, timezone
import re
from zoneinfo import ZoneInfo

SEOUL = ZoneInfo("Asia/Seoul")


def calendar_text(value):
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", "", value)
    return (value.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n")
            .replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,"))


def fold_line(line):
    lines = []
    part = []
    size = 0
    for char in line:
        length = len(char.encode("utf-8"))
        if size + length > 75:
            lines.append("".join(part))
            part = [" "]
            size = 1
        part.append(char)
        size += length
    return "\r\n".join([*lines, "".join(part)])


def render_schedule(rows, generated=None):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "CALSCALE:GREGORIAN",
             "PRODID:-//Contract Manager//KO"]
    stamp = (generated or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    for item in rows:
        if not item["date"] or item["progress"] == "done":
            continue
        day = item["date"].replace("-", "")
        start = f"DTSTART;VALUE=DATE:{day}"
        if item.get("local_time"):
            if item.get("utc"):
                instant = datetime.fromisoformat(item["utc"]).astimezone(timezone.utc)
            else:
                local = datetime.fromisoformat(item["date"] + "T" + item["local_time"])
                instant = local.replace(tzinfo=SEOUL).astimezone(timezone.utc)
            start = "DTSTART:" + instant.strftime("%Y%m%dT%H%M%SZ")
        summary = calendar_text(f"{item['title']} · {item['action']}")
        explanation = calendar_text(item.get("explanation", ""))
        lines.extend(["BEGIN:VEVENT", f"UID:{item['id']}-{day}@contract-manager", f"DTSTAMP:{stamp}",
                      start, "SUMMARY:" + summary, "DESCRIPTION:" + explanation, "END:VEVENT"])
    return "\r\n".join([*(fold_line(line) for line in lines), "END:VCALENDAR", ""])

