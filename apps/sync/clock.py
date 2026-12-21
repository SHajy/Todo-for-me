"""Time + logical clock helpers. ``now()`` is the single seam tests monkeypatch."""
from __future__ import annotations

import datetime as dt

TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


def now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def to_ts(value: dt.datetime) -> str:
    """Fixed-width UTC string: lexicographic order == chronological order."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt.UTC)
    return value.astimezone(dt.UTC).strftime(TS_FORMAT)


def now_ts() -> str:
    return to_ts(now())


def parse_ts(text: str) -> dt.datetime:
    return dt.datetime.strptime(text, TS_FORMAT).replace(tzinfo=dt.UTC)
