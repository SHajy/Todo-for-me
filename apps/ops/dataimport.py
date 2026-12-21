"""Parse (preview) and apply imports: our own CSV and Todoist CSV. Limits: 2 MB, 5000 rows."""
import csv
import io
import re
from datetime import date, time

from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.errors import CoreError, ValidationFailedError

from .dataexport import unsafe_cell

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
TODOIST = "todoist"
OWN = "own"
_DATE_DMY = re.compile(r"^(\d{1,2})[./](\d{1,2})[./](\d{4})$")
_TIME = re.compile(r"\b(\d{1,2}):(\d{2})\b")


def decode(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ValidationFailedError(_("Dosya 2 MB sınırını aşıyor"))
    for enc in ("utf-8-sig", "cp1254"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValidationFailedError(_("Dosya kodlaması okunamadı"))


def _reader(text: str) -> csv.DictReader:
    head = text.split("\n", 1)[0]
    delim = ";" if head.count(";") > head.count(",") else ","
    return csv.DictReader(io.StringIO(text, newline=""), delimiter=delim)


def detect(fieldnames) -> str:
    names = {(n or "").strip().lower() for n in fieldnames or []}
    if {"type", "content"} <= names:
        return TODOIST
    if "title" in names:
        return OWN
    raise ValidationFailedError(_("CSV biçimi tanınmadı (Todo dışa aktarımı ya da Todoist bekleniyor)"))


def _norm_row(row: dict) -> dict:
    return {(k or "").strip().lower(): (v or "") for k, v in row.items() if k is not None}


def _date(value: str) -> date | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        pass
    m = _DATE_DMY.match(value)
    if m:
        try:
            return date(int(m[3]), int(m[2]), int(m[1]))
        except ValueError:
            return None
    return None


def _todoist_when(text: str):
    """(due_date, due_time, recurrence, recurrence_text) from a Todoist DATE cell, best effort."""
    text = (text or "").strip()
    if not text:
        return None, None, None, ""
    from apps.tasks.parsing import parse
    d = _date(text)
    t = _TIME.search(text)
    due_time = time(int(t[1]), int(t[2])) if t and int(t[1]) < 24 and int(t[2]) < 60 else None
    if d:
        return d, due_time, None, ""
    parsed = parse("x " + text, timezone.localdate())
    return parsed.due_date, parsed.due_time or due_time, parsed.recurrence, parsed.recurrence_text


def parse_rows(text: str, fmt: str | None = None) -> tuple[str, list[dict], list[str]]:
    """-> (format, rows, warnings). Row = dict(key, parent_key, title, description, project, section,
    labels, priority, status, due_date, due_time, recurrence, recurrence_text, line)."""
    reader = _reader(text)
    fmt = fmt or detect(reader.fieldnames)
    rows, warnings = [], []
    section, last_by_indent, last_key = "", {}, None
    for line, raw in enumerate(reader, start=2):
        if len(rows) >= MAX_ROWS:
            raise ValidationFailedError(_("En fazla %(n)d satır içe aktarılabilir") % {"n": MAX_ROWS})
        r = _norm_row(raw)
        if fmt == TODOIST:
            kind = r.get("type", "").strip().lower()
            if kind == "section":
                section, last_by_indent = r.get("content", "").strip(), {}
                continue
            if kind == "note" and last_key is not None and rows:
                target = next(x for x in rows if x["key"] == last_key)
                target["description"] = (target["description"] + "\n" + r.get("content", "")).strip()
                continue
            if kind != "task":
                continue
            title = r.get("content", "").strip()
            try:
                indent = max(1, int(r.get("indent") or 1))
                pr = 5 - int(r.get("priority") or 4)   # Todoist PRIORITY 4 = P1
            except ValueError:
                warnings.append(_("Satır %(l)d: sayı alanı geçersiz") % {"l": line})
                continue
            pr = min(4, max(1, pr))
            parent_key = None
            if indent > 1:
                parent_key = last_by_indent.get(1)         # only one subtask level: deeper ones attach to level 1  # noqa: E501
            due, due_time, rec, rec_text = _todoist_when(r.get("date", ""))
            if r.get("date", "").strip() and not (due or rec):
                warnings.append(_("Satır %(l)d: tarih anlaşılamadı (“%(d)s”)") % {"l": line, "d": r["date"][:40]})  # noqa: E501
            row = {"key": line, "parent_key": parent_key, "title": title, "description": r.get("description", ""),  # noqa: E501
                   "project": "", "section": section, "labels": [], "priority": pr, "status": "todo",
                   "due_date": due, "due_time": due_time, "recurrence": rec, "recurrence_text": rec_text,
                   "line": line}
            last_by_indent[indent] = line
            last_by_indent = {k: v for k, v in last_by_indent.items() if k <= indent}
            last_key = line
        else:
            title = unsafe_cell(r.get("title", "")).strip()
            try:
                pr = int(r.get("priority") or 4)
            except ValueError:
                pr = 4
            pid = (r.get("id") or "").strip()
            parent = (r.get("parent_id") or "").strip()
            due_time = None
            m = _TIME.search(r.get("due_time", ""))
            if m and int(m[1]) < 24 and int(m[2]) < 60:
                due_time = time(int(m[1]), int(m[2]))
            row = {"key": int(pid) if pid.isdigit() else -line, "parent_key": int(parent) if parent.isdigit() else None,  # noqa: E501
                   "title": title, "description": unsafe_cell(r.get("description", "")),
                   "project": unsafe_cell(r.get("project", "")).strip(), "section": unsafe_cell(r.get("section", "")).strip(),  # noqa: E501
                   "labels": [x.strip() for x in unsafe_cell(r.get("labels", "")).split("|") if x.strip()],
                   "priority": pr if pr in (1, 2, 3, 4) else 4,
                   "status": "done" if r.get("status", "").strip() == "done" else "todo",
                   "due_date": _date(r.get("due_date", "")), "due_time": due_time, "recurrence": None,
                   "recurrence_text": unsafe_cell(r.get("recurrence_text", "")), "line": line}
            if r.get("due_date", "").strip() and row["due_date"] is None:
                warnings.append(_("Satır %(l)d: tarih geçersiz") % {"l": line})
        if not row["title"]:
            warnings.append(_("Satır %(l)d: başlık boş, atlandı") % {"l": line})
            continue
        if len(row["title"]) > 500:
            warnings.append(_("Satır %(l)d: başlık çok uzun, atlandı") % {"l": line})
            continue
        rows.append(row)
    if not rows:
        raise ValidationFailedError(_("İçe aktarılacak görev bulunamadı"))
    return fmt, rows, warnings


def summary(fmt: str, rows: list[dict], warnings: list[str], project_name: str) -> dict:
    projects = sorted({r["project"] for r in rows if r["project"]} | ({project_name} if project_name else set()))  # noqa: E501
    sections = sorted({r["section"] for r in rows if r["section"]})
    return {"format": fmt, "count": len(rows), "subtasks": sum(1 for r in rows if r["parent_key"]),
            "projects": projects, "sections": sections, "warnings": warnings[:50], "sample": rows[:15]}


def apply(user, rows: list[dict], project_name: str = "") -> list[int]:
    """Create everything in one transaction; returns created task ids."""
    from django.db import transaction

    from apps.labels import services as labels
    from apps.projects import selectors as psel
    from apps.projects import services as psrv
    from apps.tasks import services as tasks

    try:
        from apps.activity import services as activity
        quiet = activity.suppress
    except Exception:
        import contextlib
        quiet = contextlib.nullcontext
    projects: dict[str, object] = {}
    sections: dict[tuple, object] = {}

    def project_for(name):
        if not name:
            return None
        if name not in projects:
            projects[name] = psel.find_by_name(user, name) or psrv.create_project(user, name=name)
        return projects[name]

    def section_for(project, name):
        if not (project and name):
            return None
        key = (project.pk, name)
        if key not in sections:
            sections[key] = next((s for s in psel.list_sections(user, project.pk) if s.name == name), None) \
                or psrv.create_section(user, project.pk, name)
        return sections[key]

    created: dict[int, int] = {}
    ids: list[int] = []
    pending = list(rows)
    with transaction.atomic(), quiet():
        for _pass in range(3):               # parents first; children whose parent was skipped become top-level  # noqa: E501
            later = []
            for r in pending:
                if r["parent_key"] and r["parent_key"] not in created and _pass < 2 \
                        and any(x["key"] == r["parent_key"] for x in pending):
                    later.append(r)
                    continue
                pname = r["project"] or project_name or ("Todoist" if r["section"] else "")
                proj = project_for(pname)
                sec = section_for(proj, r["section"])
                fields = {"description": r["description"][:20000], "priority": r["priority"],
                          "due_date": r["due_date"], "due_time": r["due_time"]}
                if r["recurrence"]:
                    fields.update(recurrence=r["recurrence"], recurrence_text=r["recurrence_text"])
                if proj:
                    fields["project_id"] = proj.pk
                if sec:
                    fields["section_id"] = sec.pk
                if r["parent_key"] in created:
                    fields["parent_id"] = created[r["parent_key"]]
                if r["labels"]:
                    fields["label_ids"] = [labels.get_or_create_label(user, n).pk for n in r["labels"]]
                try:
                    task = tasks.create_task(user, title=r["title"], **fields)
                    if r["status"] == "done":
                        tasks.complete_task(user, task.pk)
                except CoreError:
                    continue
                created[r["key"]] = task.pk
                ids.append(task.pk)
            pending = later
            if not pending:
                break
    return ids
