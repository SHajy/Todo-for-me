"""Regex suggestions (title / date / amount) from OCR text. Pure, no Django."""
import re
from datetime import date

MONTHS = {
    "ocak": 1, "şubat": 2, "subat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "mayis": 5, "haziran": 6,
    "temmuz": 7, "ağustos": 8, "agustos": 8, "eylül": 9, "eylul": 9, "ekim": 10, "kasım": 11, "kasim": 11,
    "aralık": 12, "aralik": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
    "января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6, "июля": 7, "августа": 8,
    "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12,
}
DUE_WORDS = ("son ödeme", "son odeme", "vade", "son tarih", "due", "срок", "оплатить до", "pay by")
TOTAL_WORDS = ("genel toplam", "ödenecek", "odenecek", "toplam", "tutar", "total", "amount due", "итого", "к оплате")  # noqa: E501

NUM_DATE = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b")
ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
WORD_DATE = re.compile(r"\b(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşüА-Яа-я]+)\s+(\d{4})\b")
CUR = r"(?:TL|TRY|₺|USD|EUR|\$|€|руб\.?|₽|RUB)"
AMOUNT = re.compile(
    rf"(?:(?P<pre>{CUR})\s*)?(?P<num>\d{{1,3}}(?:[.,\s]\d{{3}})*(?:[.,]\d{{2}})|\d+[.,]\d{{2}})(?:\s*(?P<post>{CUR}))?",
    re.I)


def _mk(y, m, d):
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _dates(line: str) -> list[date]:
    out = []
    for m in ISO_DATE.finditer(line):
        out.append(_mk(int(m[1]), int(m[2]), int(m[3])))
    for m in NUM_DATE.finditer(line):
        out.append(_mk(int(m[3]), int(m[2]), int(m[1])))
    for m in WORD_DATE.finditer(line):
        mon = MONTHS.get(m[2].lower())
        if mon:
            out.append(_mk(int(m[3]), mon, int(m[1])))
    return [d for d in out if d and 2000 <= d.year <= 2100]


def find_date(text: str) -> str:
    first = ""
    for line in text.splitlines():
        found = _dates(line)
        if not found:
            continue
        if any(w in line.lower() for w in DUE_WORDS):
            return found[0].isoformat()
        first = first or found[0].isoformat()
    return first


def _normalize(num: str) -> str:
    num = num.replace(" ", "")
    if "," in num and "." in num:
        dec = "," if num.rfind(",") > num.rfind(".") else "."
        thousand = "." if dec == "," else ","
        num = num.replace(thousand, "").replace(dec, ".")
    elif "," in num:
        num = num.replace(",", ".") if len(num.rsplit(",", 1)[1]) == 2 else num.replace(",", "")
    elif num.count(".") > 1:
        head, tail = num.rsplit(".", 1)
        num = head.replace(".", "") + "." + tail
    return num


def _currency(sym: str | None) -> str:
    s = (sym or "").upper().strip(".")
    return {"₺": "TL", "TRY": "TL", "$": "USD", "€": "EUR", "РУБ": "RUB", "₽": "RUB"}.get(s, s)


def find_amount(text: str) -> str:
    best, fallback = "", ""
    for line in text.splitlines():
        for m in AMOUNT.finditer(line):
            try:
                value = float(_normalize(m["num"]))
            except ValueError:
                continue
            cur = _currency(m["pre"] or m["post"])
            shown = f"{value:.2f}" + (f" {cur}" if cur else "")
            if any(w in line.lower() for w in TOTAL_WORDS):
                best = shown                    # last "total" line wins (grand total comes last)
            elif cur and not fallback:
                fallback = shown
    return best or fallback


def find_title(text: str) -> str:
    for line in text.splitlines():
        clean = re.sub(r"\s+", " ", line).strip(" -_|:\t")
        if sum(ch.isalpha() for ch in clean) >= 4:
            return clean[:120]
    return ""


def suggest(text: str) -> dict:
    return {"title": find_title(text), "date": find_date(text), "amount": find_amount(text)}
