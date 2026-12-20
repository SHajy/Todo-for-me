"""Length-preserving normalisation and a mask-aware regex scanner."""
from __future__ import annotations

import re

_MAP = str.maketrans({"İ": "i", "I": "i", "ı": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
                      "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c", "’": "'"})


def normalize(text: str) -> str:
    """Lowercase + fold Turkish letters, one output char per input char."""
    return text.translate(_MAP).lower()


class Scanner:
    def __init__(self, text: str):
        self.text = text
        self.n = normalize(text)
        assert len(self.n) == len(text)
        self.used = [False] * len(text)

    def find(self, pattern: str, flags: int = 0):
        """First match of ``pattern`` (on normalised text) not touching consumed chars."""
        for m in re.finditer(pattern, self.n, flags):
            if not any(self.used[m.start():m.end()]):
                return m
        return None

    def take(self, m) -> str:
        """Consume a match; return the original text it covered."""
        for i in range(m.start(), m.end()):
            self.used[i] = True
        return self.text[m.start():m.end()]

    def remainder(self) -> str:
        out = "".join(" " if u else c for c, u in zip(self.text, self.used, strict=True))
        out = re.sub(r"\s+", " ", out).strip()
        return out.strip(" ,;:-–—")
