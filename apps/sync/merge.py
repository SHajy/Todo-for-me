"""Pure conflict resolution (no Django). Field-level last-writer-wins.

A field's clock is the pair (timestamp, origin device id); the larger pair wins, so equal timestamps
are decided by the higher device id string. Replaying the same input never changes the result.
"""
from __future__ import annotations

DELETED = "deleted_at"


def beats(ts: str, origin: str, cur_ts: str | None, cur_origin: str) -> bool:
    if cur_ts is None:
        return True
    return (ts, origin) > (cur_ts, cur_origin)


def merge_fields(vals: dict, times: dict, origins: dict, inc_vals: dict, inc_times: dict,
                 inc_origins: dict) -> tuple[dict, dict, dict, set]:
    """Return (vals, times, origins, changed_field_names) after merging the incoming record."""
    vals, times, origins, changed = dict(vals), dict(times), dict(origins), set()
    for name, value in inc_vals.items():
        ts = inc_times.get(name)
        if ts is None:
            continue
        origin = inc_origins.get(name, "")
        if beats(ts, origin, times.get(name), origins.get(name, "")):
            if vals.get(name) != value or name not in vals:
                changed.add(name)
            vals[name], times[name], origins[name] = value, ts, origin
    return vals, times, origins, changed


def revive_if_edited(vals: dict, times: dict, origins: dict, soft: bool) -> bool:
    """A soft-delete only wins when it is newer than every other field edit; otherwise un-delete."""
    if not soft or not vals.get(DELETED):
        return False
    others = [(t, origins.get(n, "")) for n, t in times.items() if n != DELETED]
    if not others:
        return False
    newest = max(others)
    if newest[0] > times.get(DELETED, ""):
        vals[DELETED], times[DELETED], origins[DELETED] = None, newest[0], newest[1]
        return True
    return False


def newest_time(times: dict, skip: str | None = None) -> str:
    return max((t for n, t in times.items() if n != skip), default="")
