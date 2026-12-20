"""Minimal gettext tooling (no GNU gettext needed, works on Windows).

    python scripts/i18n.py extract   # list every msgid found in templates/ and apps/
    python scripts/i18n.py sync      # add missing msgids (empty msgstr) to locale/*/LC_MESSAGES/django.po
    python scripts/i18n.py compile   # django.po -> django.mo (what Django loads)
    python scripts/i18n.py check     # fail if any msgid is untranslated in en/ru

Source strings are Turkish; tr needs no catalog.
"""
import ast
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ["en", "ru"]
TPL_TRANS = re.compile(r"""\{%\s*trans\s+("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')""")
TPL_UNDERSCORE = re.compile(r"""\b_\(\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')\s*\)""")
PY_CALL = re.compile(r"""\b(?:_|_l|gettext|gettext_lazy)\(\s*("(?:[^"\\]|\\.)*")""")


def _unquote(lit: str) -> str:
    return ast.literal_eval(lit)


def extract() -> list[str]:
    found: dict[str, None] = {}
    for p in sorted((ROOT / "templates").rglob("*.html")):
        text = p.read_text(encoding="utf-8")
        for rx in (TPL_TRANS, TPL_UNDERSCORE):
            for m in rx.finditer(text):
                found[_unquote(m.group(1))] = None
    for p in sorted((ROOT / "apps").rglob("*.py")):
        if "tests" in p.parts or "migrations" in p.parts or "api" in p.parts:
            continue
        text = p.read_text(encoding="utf-8")
        for m in PY_CALL.finditer(text):
            found[_unquote(m.group(1))] = None
    return list(found)


# ---------------------------------------------------------------- .po parsing/writing
def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def read_po(path: Path) -> dict[str, str]:
    entries, msgid, msgstr, cur = {}, None, None, None
    for raw in path.read_text(encoding="utf-8").splitlines() + [""]:
        line = raw.strip()
        if line.startswith("msgid "):
            if msgid is not None:
                entries[msgid] = msgstr or ""
            msgid, msgstr, cur = ast.literal_eval(line[6:]), "", "id"
        elif line.startswith("msgstr "):
            msgstr, cur = ast.literal_eval(line[7:]), "str"
        elif line.startswith('"') and cur:
            part = ast.literal_eval(line)
            if cur == "id":
                msgid += part
            else:
                msgstr += part
    if msgid is not None:
        entries[msgid] = msgstr or ""
    return entries


HEADER = {
    "en": "Language: en\\nPlural-Forms: nplurals=2; plural=(n != 1);\\n",
    "ru": "Language: ru\\nPlural-Forms: nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : "
          "n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);\\n",
}


def write_po(path: Path, lang: str, entries: dict[str, str]) -> None:
    out = ['msgid ""', 'msgstr ""', '"Content-Type: text/plain; charset=UTF-8\\n"',
           f'"{HEADER[lang]}"', ""]
    for msgid, msgstr in entries.items():
        if not msgid:
            continue
        out += [f'msgid "{_esc(msgid)}"', f'msgstr "{_esc(msgstr)}"', ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")


def po_path(lang: str) -> Path:
    return ROOT / "locale" / lang / "LC_MESSAGES" / "django.po"


def sync() -> None:
    ids = extract()
    for lang in LOCALES:
        p = po_path(lang)
        have = read_po(p) if p.exists() else {}
        merged = {i: have.get(i, "") for i in ids}
        write_po(p, lang, merged)
        print(f"{lang}: {len(ids)} ids, {sum(1 for v in merged.values() if not v)} untranslated")


# ---------------------------------------------------------------- .mo compiling (msgfmt equivalent)
def compile_mo(lang: str) -> int:
    p = po_path(lang)
    entries = {k: v for k, v in read_po(p).items() if v}
    header = (f"Content-Type: text/plain; charset=UTF-8\n{HEADER[lang].replace(chr(92) + 'n', chr(10))}")
    entries[""] = header
    keys = sorted(entries)
    ids = strs = b""
    offsets = []
    for k in keys:
        kb, vb = k.encode("utf-8"), entries[k].encode("utf-8")
        offsets.append((len(ids), len(kb), len(strs), len(vb)))
        ids += kb + b"\0"
        strs += vb + b"\0"
    n = len(keys)
    keystart = 7 * 4 + 16 * n
    valstart = keystart + len(ids)
    kt, vt = [], []
    for o1, l1, o2, l2 in offsets:
        kt += [l1, o1 + keystart]
        vt += [l2, o2 + valstart]
    data = struct.pack("Iiiiiii", 0x950412DE, 0, n, 7 * 4, 7 * 4 + n * 8, 0, 0)
    data += struct.pack(f"{len(kt)}i", *kt) + struct.pack(f"{len(vt)}i", *vt) + ids + strs
    p.with_suffix(".mo").write_bytes(data)
    return n - 1


def missing(lang: str) -> list[str]:
    have = read_po(po_path(lang)) if po_path(lang).exists() else {}
    return [i for i in extract() if not have.get(i)]


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "extract":
        print("\n".join(extract()))
    elif cmd == "sync":
        sync()
    elif cmd == "compile":
        for lg in LOCALES:
            print(f"{lg}: {compile_mo(lg)} messages")
    else:
        bad = {lg: missing(lg) for lg in LOCALES}
        for lg, ms in bad.items():
            print(lg, "missing:", len(ms), *ms[:10], sep="\n  " if ms else " ")
        sys.exit(1 if any(bad.values()) else 0)
