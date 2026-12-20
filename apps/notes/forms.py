"""Tiny request-parsing helpers (views stay thin)."""
from datetime import date


def to_int(value):
    value = (value or "").strip()
    return int(value) if value.isdigit() else None


def to_date(value):
    try:
        return date.fromisoformat((value or "").strip()) if value else None
    except ValueError:
        return None


def int_list(values):
    return [int(v) for v in values if str(v).isdigit()]
