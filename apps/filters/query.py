"""Filter query language: recursive-descent parser -> AST (pure python).

Grammar (precedence ``!`` > ``&`` > ``|``)::

    expr := and ('|' and)* ; and := not ('&' not)* ; not := '!' not | atom
    atom := '(' expr ')' | term

Terms: bugün|today, yarın|tomorrow, gecikmiş|overdue, "N gün|N days", tarihsiz|"no date",
p1..p4, @label, #project, ##project (with subprojects), ara:text, #"Ana Proje".
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from apps.core.errors import ValidationFailedError

MAX_LEN = 500
MAX_DEPTH = 20
_STOP = "&|()"


class FilterSyntaxError(ValidationFailedError):
    def __init__(self, message: str, pos: int = 0):
        super().__init__(message)
        self.message, self.pos = message, pos


@dataclass(frozen=True)
class Term:
    kind: str  # today tomorrow overdue days nodate priority label project project_tree search
    value: object = None
    pos: int = 0


@dataclass(frozen=True)
class Not:
    node: object


@dataclass(frozen=True)
class And:
    left: object
    right: object


@dataclass(frozen=True)
class Or:
    left: object
    right: object


_TRANS = str.maketrans({"İ": "i", "I": "i", "ı": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g",
                        "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "ç": "c", "Ç": "c"})


def norm(s: str) -> str:
    return s.translate(_TRANS).lower()


_WORDS = {"bugun": "today", "today": "today", "yarin": "tomorrow", "tomorrow": "tomorrow",
          "gecikmis": "overdue", "overdue": "overdue", "tarihsiz": "nodate", "no date": "nodate",
          "nodate": "nodate"}


class _Parser:
    def __init__(self, s: str):
        self.s, self.i, self.depth = s, 0, -1

    def ws(self):
        while self.i < len(self.s) and self.s[self.i].isspace():
            self.i += 1

    def peek(self) -> str:
        self.ws()
        return self.s[self.i] if self.i < len(self.s) else ""

    def enter(self):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise FilterSyntaxError("Too deeply nested", self.i)

    def expr(self):
        self.enter()
        node = self.and_()
        while self.peek() == "|":
            self.i += 1
            node = Or(node, self.and_())
        self.depth -= 1
        return node

    def and_(self):
        node = self.not_()
        while self.peek() == "&":
            self.i += 1
            node = And(node, self.not_())
        return node

    def not_(self):
        if self.peek() == "!":
            self.i += 1
            self.enter()
            node = Not(self.not_())
            self.depth -= 1
            return node
        return self.atom()

    def atom(self):
        c = self.peek()
        if c == "(":
            self.i += 1
            node = self.expr()
            if self.peek() != ")":
                raise FilterSyntaxError("Expected ')'", self.i)
            self.i += 1
            return node
        if c in ("", ")", "&", "|"):
            raise FilterSyntaxError("Expected a term" if c == "" else f"Unexpected '{c}'", self.i)
        return self.term()

    def quoted_or_run(self, stop_ws: bool) -> str:
        if self.i < len(self.s) and self.s[self.i] in "\"“":
            end = max(self.s.find('"', self.i + 1), self.s.find("”", self.i + 1))
            if end < 0:
                raise FilterSyntaxError("Unterminated quote", self.i)
            val = self.s[self.i + 1:end]
            self.i = end + 1
            return val
        j = self.i
        while j < len(self.s) and self.s[j] not in _STOP and not (stop_ws and self.s[j].isspace()):
            j += 1
        val, self.i = self.s[self.i:j], j
        return val.strip()

    def term(self):
        start = self.i
        s = self.s
        if s[start] == "@":
            self.i += 1
            val = self.quoted_or_run(True)
            if not val:
                raise FilterSyntaxError("Label name expected", start)
            return Term("label", val, start)
        if s[start] == "#":
            kind = "project"
            self.i += 1
            if self.i < len(s) and s[self.i] == "#":
                kind = "project_tree"
                self.i += 1
            val = self.quoted_or_run(True)
            if not val:
                raise FilterSyntaxError("Project name expected", start)
            return Term(kind, val, start)
        m = re.match(r"ara\s*:", norm(s[start:]))
        if m:
            self.i = start + m.end()
            self.ws()
            val = self.quoted_or_run(False)
            if not val:
                raise FilterSyntaxError("Search text expected", start)
            return Term("search", val, start)
        j = start
        while j < len(s) and s[j] not in _STOP:
            j += 1
        raw = s[start:j].strip()
        self.i = j
        w = re.sub(r"\s+", " ", norm(raw))
        if w in _WORDS:
            return Term(_WORDS[w], None, start)
        m = re.fullmatch(r"p([1-4])", w)
        if m:
            return Term("priority", int(m.group(1)), start)
        m = re.fullmatch(r"(\d{1,4}) ?(?:gun|days?)", w)
        if m:
            return Term("days", int(m.group(1)), start)
        raise FilterSyntaxError(f"Unknown term: {raw!r}", start)


def parse(query: str):
    """Parse ``query`` into an AST of Term/Not/And/Or. Raises FilterSyntaxError(message, pos)."""
    if len(query) > MAX_LEN:
        raise FilterSyntaxError(f"Query longer than {MAX_LEN} characters", MAX_LEN)
    if not query.strip():
        raise FilterSyntaxError("Empty query", 0)
    p = _Parser(query)
    node = p.expr()
    if p.peek():
        raise FilterSyntaxError(f"Unexpected '{p.peek()}'", p.i)
    return node
