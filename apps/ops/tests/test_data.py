import csv
import io
import json
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.activity import services as activity
from apps.ops import dataexport, dataimport
from apps.projects import services as projects
from apps.tasks import services as tasks
from apps.tasks.models import Task

pytestmark = pytest.mark.django_db


def rows_of(data: bytes, delimiter=","):
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=delimiter))


# ---- export ---------------------------------------------------------------------------
def test_csv_ascii_headers_bom_and_semicolon(user):
    tasks.create_task(user, title="Ürün; alın, \"hemen\"")
    data = dataexport.to_csv(user, delimiter=";")
    assert data.startswith(b"\xef\xbb\xbf")
    header, row = rows_of(data, ";")[:2]
    assert all(h.isascii() for h in header) and header[:2] == ["id", "title"]
    assert row[1] == "Ürün; alın, \"hemen\""


@pytest.mark.parametrize("title", ["=1+1", "+cmd|' /C calc'!A0", "-2+3", "@SUM(A1)", "  =HYPERLINK(\"x\")", "\tTAB"])  # noqa: E501
def test_csv_formula_injection_escaped(user, title):
    stored = tasks.create_task(user, title=title).title
    cell = rows_of(dataexport.to_csv(user))[1][1]
    if stored.startswith(dataexport.DANGEROUS):
        assert cell == "'" + stored


def test_csv_escape_roundtrip():
    assert dataexport.unsafe_cell(dataexport.safe_cell("=x")) == "=x"
    assert dataexport.unsafe_cell("'normal") == "'normal"


def test_exports_only_own_data(user, other):
    tasks.create_task(other, title="Başkasının")
    tasks.create_task(user, title="Benim")
    assert b"Ba\xc5\x9fkas" not in dataexport.to_csv(user)
    assert "Başkasının" not in dataexport.to_json(user).decode()


def test_json_full_export_schema(user):
    proj = projects.create_project(user, name="İş")
    t = tasks.create_task(user, title="X", project_id=proj.pk, priority=1, due_date=date(2030, 1, 2))
    tasks.add_checklist_item(user, t.pk, "alt madde")
    doc = json.loads(dataexport.to_json(user))
    assert doc["schema"] == "todo-export" and doc["version"] == 1
    assert doc["projects"][0]["name"] == "İş"
    task = doc["tasks"][0]
    assert task["due_date"] == "2030-01-02" and task["priority"] == 1 and task["checklist"][0]["text"] == "alt madde"  # noqa: E501
    assert set(doc) >= {"projects", "sections", "labels", "filters", "tasks", "exported_at"}


def test_download_headers(client, user):
    client.force_login(user)
    r = client.get(reverse("ops:export_csv"), {"sep": ";"})
    assert r["Content-Disposition"].startswith("attachment") and r["X-Content-Type-Options"] == "nosniff"
    assert client.get(reverse("ops:export_json"))["Content-Type"].startswith("application/json")
    assert client.get(reverse("ops:data")).status_code == 200


# ---- import: own CSV ------------------------------------------------------------------
def test_own_csv_roundtrip_with_subtasks_and_labels(user, other):
    proj = projects.create_project(user, name="İş")
    parent = tasks.create_task(user, title="=Ana", project_id=proj.pk, priority=2, due_date=date(2030, 5, 5))
    tasks.create_task(user, title="Alt", parent_id=parent.pk)
    data = dataexport.to_csv(user)
    fmt, rows, warnings = dataimport.parse_rows(data.decode("utf-8-sig"))
    assert fmt == "own" and not warnings
    ids = dataimport.apply(other, rows)
    assert len(ids) == 2
    new_parent = Task.objects.get(user=other, title="=Ana")
    assert new_parent.priority == 2 and new_parent.due_date == date(2030, 5, 5) and new_parent.project.name == "İş"  # noqa: E501
    assert Task.objects.get(user=other, title="Alt").parent_id == new_parent.pk


def test_own_csv_semicolon_and_cp1254_bytes(user):
    text = "title;priority;due_date\nÇiçek al;1;2030-02-03\n"
    fmt, rows, _w = dataimport.parse_rows(dataimport.decode(text.encode("cp1254")))
    assert rows[0]["title"] == "Çiçek al" and rows[0]["priority"] == 1 and rows[0]["due_date"] == date(2030, 2, 3)  # noqa: E501


def test_blank_titles_skipped_with_warning():
    _f, rows, warnings = dataimport.parse_rows("title\nA\n\n \nB\n")
    assert [r["title"] for r in rows] == ["A", "B"] and len(warnings) == 1


# ---- import: Todoist ------------------------------------------------------------------
TODOIST = """TYPE,CONTENT,DESCRIPTION,PRIORITY,INDENT,AUTHOR,RESPONSIBLE,DATE,DATE_LANG,TIMEZONE
section,Hazırlık,,,,,,,,
task,Rapor yaz,Detay,4,1,Ben (1),,2030-03-15,en,UTC
task,Taslak,,3,2,Ben (1),,,en,UTC
task,Derin,,1,3,Ben (1),,,en,UTC
note,Bir not,,,,,,,,
,,,,,,,,,
section,Sonra,,,,,,,,
task,Düşük,,1,1,Ben (1),,every monday,en,UTC
task,Tarihsiz saçma,,2,1,Ben (1),,blorp flarp,en,UTC
"""


def test_todoist_mapping():
    fmt, rows, warnings = dataimport.parse_rows(TODOIST)
    assert fmt == "todoist"
    by = {r["title"]: r for r in rows}
    assert by["Rapor yaz"]["priority"] == 1                                 # PRIORITY 4 = P1
    assert by["Taslak"]["priority"] == 2 and by["Düşük"]["priority"] == 4
    assert by["Rapor yaz"]["section"] == "Hazırlık" and by["Düşük"]["section"] == "Sonra"
    assert by["Taslak"]["parent_key"] == by["Rapor yaz"]["key"]
    assert by["Derin"]["parent_key"] == by["Rapor yaz"]["key"]              # one subtask level only
    assert by["Rapor yaz"]["due_date"] == date(2030, 3, 15)
    assert by["Düşük"]["recurrence"]
    assert any("blorp" in w for w in warnings)


def test_todoist_apply_creates_sections_and_tasks(user):
    _f, rows, _w = dataimport.parse_rows(TODOIST)
    ids = dataimport.apply(user, rows, "Todoist Proje")
    assert len(ids) == 5
    t = Task.objects.get(user=user, title="Rapor yaz")
    assert t.project.name == "Todoist Proje" and t.section.name == "Hazırlık"
    assert "Bir not" in Task.objects.get(user=user, title="Derin").description  # note follows its task
    assert Task.objects.get(user=user, title="Taslak").parent_id == t.pk


# ---- limits ---------------------------------------------------------------------------
def test_limits():
    with pytest.raises(Exception, match="2 MB"):
        dataimport.decode(b"x" * (2 * 1024 * 1024 + 1))
    big = "title\n" + "\n".join(f"t{i}" for i in range(5001))
    with pytest.raises(Exception, match="5000"):
        dataimport.parse_rows(big)
    assert len(dataimport.parse_rows("title\n" + "\n".join(f"t{i}" for i in range(5000)))[1]) == 5000


def test_unknown_format_rejected():
    with pytest.raises(Exception, match="tanınmadı"):
        dataimport.parse_rows("foo,bar\n1,2\n")


# ---- views: preview first, confirm once, undo ---------------------------------------
def _upload(client, text, **extra):
    return client.post(reverse("ops:import_preview"), {"file": SimpleUploadedFile("x.csv", text.encode()), **extra})  # noqa: E501


def test_preview_adds_nothing_then_confirm_once_then_undo(client, user):
    client.force_login(user)
    r = _upload(client, TODOIST, project="P")
    assert r.status_code == 200 and "Rapor yaz" in r.content.decode()
    assert Task.objects.count() == 0
    r = client.post(reverse("ops:import_confirm"))
    assert r.status_code == 302 and Task.objects.count() == 5
    client.post(reverse("ops:import_confirm"))                    # double submit: nothing staged any more
    assert Task.objects.count() == 5
    ev = activity.verify_chain(user)
    assert ev == []
    from apps.activity.models import ActivityEvent
    events = ActivityEvent.objects.filter(user=user, verb="ops.import")
    assert events.count() == 1 and events[0].data["count"] == 5
    activity.undo(user, events[0].pk)
    assert Task.objects.count() == 0


def test_confirm_without_preview(client, user):
    client.force_login(user)
    assert client.post(reverse("ops:import_confirm")).status_code == 302
    assert Task.objects.count() == 0


def test_bad_upload_is_flashed(client, user):
    client.force_login(user)
    assert _upload(client, "a,b\n1,2").status_code == 302


def test_import_requires_login(client):
    assert client.post(reverse("ops:import_preview"))["Location"].startswith("/giris/")
