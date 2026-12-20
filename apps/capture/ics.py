"""Pure RFC 5545 writer (no Django): escaping, CRLF, 75-octet folding."""
from datetime import UTC, date, datetime, timedelta

CRLF = "\r\n"


def esc(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n"))


def fold(line: str) -> str:
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode())
        if size + n > 75:
            out.append(cur)
            cur, size = " ", 1
        cur += ch
        size += n
    out.append(cur)
    return CRLF.join(out)


def _ymd(d: date) -> str:
    return d.strftime("%Y%m%d")


def _utc(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


class Calendar:
    def __init__(self, name: str, prodid: str = "-//Todo//TR//EN"):
        self.lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{prodid}", "CALSCALE:GREGORIAN",
                      f"X-WR-CALNAME:{esc(name)}"]

    def all_day(self, uid: str, day: date, summary: str, description: str = "", stamp: datetime | None = None,
                priority: int = 0):
        self.lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{_utc(stamp or datetime.now(UTC))}",
                       f"DTSTART;VALUE=DATE:{_ymd(day)}", f"DTEND;VALUE=DATE:{_ymd(day + timedelta(days=1))}",
                       f"SUMMARY:{esc(summary)}"]
        if description:
            self.lines.append(f"DESCRIPTION:{esc(description)}")
        if priority:
            self.lines.append(f"PRIORITY:{priority}")
        self.lines += ["TRANSP:TRANSPARENT", "END:VEVENT"]

    def timed(self, uid: str, start: datetime, summary: str, description: str = "", minutes: int = 30,
              stamp: datetime | None = None, priority: int = 0):
        self.lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{_utc(stamp or datetime.now(UTC))}",
                       f"DTSTART:{_utc(start)}", f"DTEND:{_utc(start + timedelta(minutes=minutes))}",
                       f"SUMMARY:{esc(summary)}"]
        if description:
            self.lines.append(f"DESCRIPTION:{esc(description)}")
        if priority:
            self.lines.append(f"PRIORITY:{priority}")
        self.lines.append("END:VEVENT")

    def render(self) -> str:
        return CRLF.join(fold(line) for line in [*self.lines, "END:VCALENDAR"]) + CRLF
