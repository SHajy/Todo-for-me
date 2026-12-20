"""Holiday CSV parsing (';' separated, UTF-8). Pure: no database access."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date

MAX_BYTES = 1_000_000
MAX_ROWS = 5000
_TRUE = {"1", "true", "yes", "evet", "e", "x", "tahmini", "estimated"}
_WORK = {"workday", "calisma", "çalışma", "calisma gunu", "çalışma günü", "work"}
_HEADER = {"date", "tarih"}


@dataclass
class Row:
    line: int
    date: date | None = None
    name: str = ""
    kind: str = "holiday"
    estimated: bool = False
    error: str = ""


@dataclass
class Parsed:
    rows: list[Row] = field(default_factory=list)
    error: str = ""


def _date(raw: str) -> date:
    raw = raw.strip()
    if "." in raw:
        d, m, y = raw.split(".")
        return date(int(y), int(m), int(d))
    return date.fromisoformat(raw)


def parse_csv(data: bytes | str) -> Parsed:
    if isinstance(data, bytes):
        if len(data) > MAX_BYTES:
            return Parsed(error="too_large")
        try:
            data = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return Parsed(error="encoding")
    out = Parsed()
    for line_no, cells in enumerate(csv.reader(io.StringIO(data), delimiter=";"), start=1):
        cells = [c.strip() for c in cells]
        if not any(cells):
            continue
        if line_no == 1 and cells[0].lower().lstrip("\ufeff") in _HEADER:
            continue
        if len(out.rows) >= MAX_ROWS:
            out.error = "too_many_rows"
            break
        row = Row(line=line_no)
        try:
            row.date = _date(cells[0])
        except (ValueError, IndexError):
            row.error = "date"
        row.name = (cells[1] if len(cells) > 1 else "")[:200]
        if not row.name and not row.error:
            row.error = "name"
        kind = (cells[2] if len(cells) > 2 else "").lower()
        row.kind = "workday" if kind in _WORK else "holiday"
        row.estimated = (cells[3].lower() in _TRUE) if len(cells) > 3 else False
        out.rows.append(row)
    if not out.rows and not out.error:
        out.error = "empty"
    return out
