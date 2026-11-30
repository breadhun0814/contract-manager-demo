"""Make explicitly cited deadline hints for review without publishing an obligation."""
from datetime import date
import re

FIXED = re.compile(r"(?:(\d{4})[-./](\d{1,2})[-./](\d{1,2})|(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일)\s*(?:까지)?")
RELATIVE = re.compile(r"(?:(?P<anchor>[가-힣\w ]{1,40}?)(?:일?로부터|\s*후|\s*다음\s*날부터)\s*)?"
                      r"(?P<days>\d{1,3})\s*(?P<unit>영업일|달력일|일)\s*(?:이내(?:에)?|안(?:에)?|까지)")


def hint(expression):
    value = expression.strip().rstrip(".")
    fixed = FIXED.fullmatch(value)
    if fixed:
        fields = fixed.groups()
        year, month, day = (int(part) for part in (fields[:3] if fields[0] else fields[3:]))
        try:
            return {"kind": "fixed", "date": date(year, month, day).isoformat()}
        except ValueError:
            return None
    relative = RELATIVE.fullmatch(value)
    if relative and 1 <= int(relative["days"]) <= 366:
        return {"kind": "relative", "event": relative["anchor"].strip() if relative["anchor"] else None,
                "days": int(relative["days"]),
                "unit": {"영업일":"business", "달력일":"calendar"}.get(relative["unit"])}
    return None

