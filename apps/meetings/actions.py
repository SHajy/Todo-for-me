"""Action items inside meeting notes (pure text parsing, no Django)."""
import hashlib
import re

LINE = re.compile(r"^\s*(?:(?:[-*+]\s*\[ \]\s+)|(?:(?:TODO|Yapılacak|YAPILACAK|Yapilacak)\s*:\s*))(\S.*?)\s*$",  # noqa: E501
                  re.IGNORECASE)
MAX_TITLE = 400


def key_of(text: str) -> str:
    norm = " ".join(text.casefold().split())
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:40]  # noqa: S324 - dedupe key, not security


def extract(notes: str) -> list[dict]:
    """[{key, text}] in order of appearance; the same text twice counts once."""
    out, seen = [], set()
    for raw in (notes or "").splitlines():
        m = LINE.match(raw)
        if not m:
            continue
        text = m.group(1)[:MAX_TITLE]
        key = key_of(text)
        if key not in seen:
            seen.add(key)
            out.append({"key": key, "text": text})
    return out
