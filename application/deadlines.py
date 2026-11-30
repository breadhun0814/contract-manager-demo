from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
import re
from zoneinfo import ZoneInfo

ZONES = {
    "Asia/Seoul": ("Asia/Seoul", "서울 시간", "한국 시간", "한국 표준시", "KST"),
    "UTC": ("UTC", "협정 세계시", "협정 세계 표준시"),
    "Asia/Tokyo": ("Asia/Tokyo", "도쿄 시간", "일본 시간", "일본 표준시", "JST"),
    "Asia/Singapore": ("Asia/Singapore", "싱가포르 시간", "싱가포르 표준시", "SGT"),
    "Europe/London": ("Europe/London", "런던 시간"),
    "Europe/Paris": ("Europe/Paris", "파리 시간"),
    "America/New_York": ("America/New_York", "뉴욕 시간"),
    "America/Los_Angeles": ("America/Los_Angeles", "로스앤젤레스 시간", "LA 시간"),
}


def resolve_time(day, clock, zone_name):
    local = datetime.fromisoformat(day + "T" + clock)
    zone = ZoneInfo(zone_name)
    instants = set()
    for fold in (0, 1):
        utc = local.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if utc.astimezone(zone).replace(tzinfo=None) == local:
            instants.add(utc)
    if len(instants) != 1:
        raise ValueError("일광 절약 시간 전환으로 해당 현지 시각을 하나의 시점으로 확정할 수 없습니다.")
    return instants.pop()


def contains_date(day, text):
    month = f"0?{day.month}" if day.month < 10 else str(day.month)
    number = f"0?{day.day}" if day.day < 10 else str(day.day)
    pattern = (rf"(?<!\d){day.year:04d}(?:년\s*{month}월\s*{number}일"
               rf"|\s*(?P<sep>[-./])\s*{month}\s*(?P=sep)\s*{number}(?!\d))")
    return re.search(pattern, text) is not None


def calculate(rule, events, calendar):
    kind = rule.get("kind")
    if kind == "fixed":
        days = [date.fromisoformat(rule["date"])] if rule.get("date") else []
        reason = "원문에 명시된 고정일"
    elif kind == "relative":
        policy = rule.get("event_policy", "single")
        labels = [rule.get("event")] if policy == "single" else list(dict.fromkeys(rule.get("event_options") or []))
        if policy not in ("single", "all_latest", "any_earliest") or (policy != "single" and len(labels) < 2):
            return [], "복합 사건의 기준 방식과 사건 목록 확인 필요"
        if any(label not in events for label in labels):
            return [], "기준 사건 미등록"
        count = rule.get("days")
        if (type(count) is not int or not 1 <= count <= 366
                or type(rule.get("inclusive")) is not bool
                or rule.get("unit") not in ("calendar", "business")
                or rule.get("adjust") not in ("none", "next", "previous")):
            return [], "일수·초일·휴일 조정 정책 확인 필요"
        dates = [date.fromisoformat(events[label]) for label in labels]
        anchor = min(dates) if policy == "any_earliest" else max(dates)
        event = " / ".join(labels)
        if policy != "single":
            event += " 중 " + ("가장 이른 날" if policy == "any_earliest" else "가장 늦은 날")
        holidays = {date.fromisoformat(day) for day in calendar["holidays"]}
        def working(day):
            return day.weekday() not in calendar["weekend"] and day not in holidays
        day = anchor if rule["inclusive"] else anchor + timedelta(days=1)
        remaining = count
        while True:
            if rule["unit"] == "calendar" or working(day):
                remaining -= 1
                if remaining == 0:
                    break
            day += timedelta(days=1)
        adjustment = rule["adjust"]
        if adjustment != "none":
            while not working(day):
                day += timedelta(days=1 if adjustment == "next" else -1)
        days = [day]
        inclusion = "초일 포함" if rule["inclusive"] else "초일 제외"
        unit = {"calendar":"달력일", "business":"영업일"}[rule["unit"]]
        holiday_policy = {"none":"없음", "next":"다음 영업일", "previous":"이전 영업일"}[adjustment]
        reason = f"{event} {anchor} · {count}{unit} · {inclusion} · 휴일 조정 {holiday_policy}"
    elif kind == "monthly":
        start = rule.get("start")
        count = rule.get("count")
        if (not start or type(count) is not int or not 1 <= count <= 60
                or rule.get("short_month") not in ("last", "skip")):
            return [], "반복 시작일·횟수·짧은 달 정책 확인 필요"
        anchor = date.fromisoformat(start)
        days = []
        for index in range(count):
            year, month = divmod(anchor.year * 12 + anchor.month - 1 + index, 12)
            last = monthrange(year, month + 1)[1]
            if anchor.day <= last or rule["short_month"] == "last":
                days.append(date(year, month + 1, min(last, anchor.day)))
        shorter = "월말로 맞춤" if rule["short_month"] == "last" else "해당 달 건너뜀"
        reason = f"{anchor}부터 {count}개월 · 해당 날짜가 없으면 {shorter}"
    else:
        return [], "해석 검토 필요"
    return [day.isoformat() for day in days], reason if days else "기한 미정"

