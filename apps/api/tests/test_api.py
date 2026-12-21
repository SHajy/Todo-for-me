import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.filters import services as fsrv
from apps.labels import services as lsrv
from apps.projects import services as psrv
from apps.tasks import services as tsrv

P = "/api/v1/"


@pytest.fixture
def c(user):
    cl = APIClient()
    cl.force_authenticate(user)
    return cl


@pytest.fixture
def ci(other):
    cl = APIClient()
    cl.force_authenticate(other)
    return cl


def today():
    return timezone.localdate()


def test_requires_auth():
    assert APIClient().get(P + "tasks/").status_code in (401, 403)


def test_task_crud(c):
    r = c.post(P + "tasks/", {"title": "Rapor", "priority": 2, "due_date": str(today())}, format="json")
    assert r.status_code == 201 and r.data["title"] == "Rapor"
    tid = r.data["id"]
    assert c.get(f"{P}tasks/{tid}/").data["priority"] == 2
    r = c.patch(f"{P}tasks/{tid}/", {"title": "Yeni", "due_time": "14:30"}, format="json")
    assert r.status_code == 200 and r.data["title"] == "Yeni" and r.data["due_time"] == "14:30:00"
    assert c.delete(f"{P}tasks/{tid}/").status_code == 204
    assert c.get(f"{P}tasks/{tid}/").status_code == 404
    assert [t["id"] for t in c.get(P + "trash/").data] == [tid]
    assert c.post(f"{P}tasks/{tid}/restore/").status_code == 200
    assert c.get(f"{P}tasks/{tid}/").status_code == 200


def test_validation_400(c):
    assert c.post(P + "tasks/", {"title": " "}, format="json").status_code == 400
    assert c.post(P + "tasks/", {"title": "x", "priority": 9}, format="json").status_code == 400
    assert c.post(P + "tasks/", {"title": "x", "due_date": "bad"}, format="json").status_code == 400
    assert c.get(P + "tasks/?view=nope").status_code == 400


def test_list_views(c, user):
    tsrv.create_task(user, title="in")
    tsrv.create_task(user, title="td", due_date=today())
    tsrv.create_task(user, title="late", due_date=today() - timedelta(days=1))
    assert [t["title"] for t in c.get(P + "tasks/?view=today").data] == ["td"]
    assert [t["title"] for t in c.get(P + "tasks/?view=overdue").data] == ["late"]
    assert len(c.get(P + "tasks/?view=all").data) == 3
    assert c.get(P + "counts/").data == {"inbox": 3, "today": 1, "overdue": 1, "upcoming": 0}


def test_complete_uncomplete_conflict(c, user):
    t = tsrv.create_task(user, title="x", due_date=today())
    r = c.post(f"{P}tasks/{t.pk}/complete/", {"expected_due_date": str(today())}, format="json")
    assert r.status_code == 200 and r.data["status"] == "done"
    assert c.post(f"{P}tasks/{t.pk}/complete/").status_code == 409
    assert c.post(f"{P}tasks/{t.pk}/uncomplete/").data["status"] == "todo"
    r = c.post(f"{P}tasks/{t.pk}/complete/", {"expected_due_date": "2000-01-01"}, format="json")
    assert r.status_code == 409


def test_complete_recurring_advances(c, user):
    t = tsrv.create_task(user, title="x", due_date=today(), recurrence={"freq": "daily"})
    r = c.post(f"{P}tasks/{t.pk}/complete/", {"expected_due_date": str(today())}, format="json")
    assert r.data["due_date"] == str(today() + timedelta(days=1)) and r.data["status"] == "todo"
    r = c.post(f"{P}tasks/{t.pk}/complete/", {"expected_due_date": str(today())}, format="json")
    assert r.status_code == 409


def test_snooze_move_myday(c, user):
    p = psrv.create_project(user, name="P")
    t = tsrv.create_task(user, title="x")
    d = str(today() + timedelta(days=2))
    assert c.post(f"{P}tasks/{t.pk}/snooze/", {"to": d}, format="json").data["due_date"] == d
    assert c.post(f"{P}tasks/{t.pk}/snooze/", {}, format="json").status_code == 400
    assert c.post(f"{P}tasks/{t.pk}/move/", {"project_id": p.pk}, format="json").data["project_id"] == p.pk
    assert c.post(f"{P}tasks/{t.pk}/move/", {"project_id": 0}, format="json").data["project_id"] is None
    assert c.post(f"{P}tasks/{t.pk}/my-day/").data["my_day_date"] == str(today())


def test_quick_add_201_then_200(c):
    cid = str(uuid.uuid4())
    body = {"text": "yarın 10:00 ara #satış !1 @ahmet", "client_id": cid}
    r = c.post(P + "quick-add/", body, format="json")
    assert r.status_code == 201 and r.data["priority"] == 1 and r.data["project_name"] == "Satış"
    assert [lab["name"] for lab in r.data["labels"]] == ["ahmet"]
    r2 = c.post(P + "quick-add/", {"text": "yarın 10:00 ara", "client_id": cid}, format="json")
    assert r2.status_code == 200 and r2.data["id"] == r.data["id"]


def test_quick_add_empty_400(c):
    assert c.post(P + "quick-add/", {"text": "!1"}, format="json").status_code == 400


def test_bulk(c, user, other):
    a, b = tsrv.create_task(user, title="a"), tsrv.create_task(user, title="b")
    f = tsrv.create_task(other, title="f")
    r = c.post(P + "tasks/bulk/", {"ids": [a.pk, b.pk, f.pk], "action": "complete"}, format="json")
    assert r.data == {"affected": 2}
    assert c.post(P + "tasks/bulk/", {"ids": [a.pk], "action": "zz"}, format="json").status_code == 400
    assert c.post(P + "tasks/bulk/", {"ids": [], "action": "delete"}, format="json").status_code == 400


def test_checklist(c, user):
    t = tsrv.create_task(user, title="x")
    r = c.post(f"{P}tasks/{t.pk}/checklist/", {"text": "adım"}, format="json")
    assert r.status_code == 201
    iid = r.data["id"]
    assert c.patch(f"{P}checklist/{iid}/", {"done": True}, format="json").data["done"] is True
    assert c.get(f"{P}tasks/{t.pk}/").data["checklist"][0]["text"] == "adım"
    assert c.delete(f"{P}checklist/{iid}/").status_code == 204


def test_search(c, user):
    tsrv.create_task(user, title="Çay molası")
    assert len(c.get(P + "search/?q=cay").data) == 1
    assert c.get(P + "search/?q=").data == []


def test_projects_sections_labels_crud(c):
    r = c.post(P + "projects/", {"name": "Ev", "color": "#112233"}, format="json")
    assert r.status_code == 201
    pid = r.data["id"]
    assert c.patch(f"{P}projects/{pid}/", {"view": "board"}, format="json").data["view"] == "board"
    assert c.post(f"{P}projects/{pid}/archive/").data["is_archived"] is True
    assert c.get(P + "projects/").data == []
    assert len(c.get(P + "projects/?archived=1").data) == 1
    s = c.post(P + "sections/", {"project_id": pid, "name": "Yapılacak"}, format="json")
    assert s.status_code == 201
    assert len(c.get(f"{P}sections/?project_id={pid}").data) == 1
    assert c.patch(f"{P}sections/{s.data['id']}/", {"name": "Y2"}, format="json").data["name"] == "Y2"
    assert c.delete(f"{P}sections/{s.data['id']}/").status_code == 204
    lab = c.post(P + "labels/", {"name": "iş"}, format="json")
    assert lab.status_code == 201
    assert c.post(P + "labels/", {"name": "İŞ"}, format="json").status_code == 409
    assert c.delete(f"{P}labels/{lab.data['id']}/").status_code == 204
    assert c.delete(f"{P}projects/{pid}/").status_code == 204


def test_filters_and_run(c, user):
    tsrv.create_task(user, title="a", due_date=today(), priority=1)
    tsrv.create_task(user, title="b", due_date=today())
    r = c.post(P + "filters/", {"name": "Acil", "query": "bugün & p1"}, format="json")
    assert r.status_code == 201
    assert [t["title"] for t in c.get(f"{P}filters/{r.data['id']}/run/").data] == ["a"]
    assert len(c.get(P + "filters/run/", {"query": "bugün"}).data) == 2
    bad = c.post(P + "filters/", {"name": "x", "query": "bugün &"}, format="json")
    assert bad.status_code == 400 and bad.data["pos"] == 7
    assert c.get(P + "filters/run/", {"query": "(("}).status_code == 400


# ---- IDOR: other user's object -> 404, per model --------------------------------------------
def test_idor_task(c, ci, other):
    t = tsrv.create_task(other, title="secret")
    for method, url in [("get", f"tasks/{t.pk}/"), ("patch", f"tasks/{t.pk}/"),
                        ("delete", f"tasks/{t.pk}/"), ("post", f"tasks/{t.pk}/complete/"),
                        ("post", f"tasks/{t.pk}/uncomplete/"), ("post", f"tasks/{t.pk}/snooze/"),
                        ("post", f"tasks/{t.pk}/move/"), ("post", f"tasks/{t.pk}/my-day/"),
                        ("post", f"tasks/{t.pk}/restore/"), ("post", f"tasks/{t.pk}/checklist/")]:
        r = getattr(c, method)(P + url, {"to": "2030-01-01", "text": "x", "title": "x"}, format="json")
        assert r.status_code == 404, (method, url, r.status_code)
    assert c.get(P + "tasks/?view=all").data == []
    assert ci.get(f"{P}tasks/{t.pk}/").status_code == 200


def test_idor_project_section(c, other):
    p = psrv.create_project(other, name="p")
    s = psrv.create_section(other, p.pk, "s")
    assert c.get(f"{P}sections/", {"project_id": p.pk}).status_code == 404
    for method, url in [("get", f"projects/{p.pk}/"), ("patch", f"projects/{p.pk}/"),
                        ("delete", f"projects/{p.pk}/"), ("post", f"projects/{p.pk}/archive/"),
                        ("get", f"sections/{s.pk}/"),
                        ("patch", f"sections/{s.pk}/"), ("delete", f"sections/{s.pk}/")]:
        assert getattr(c, method)(P + url, {"name": "x"}, format="json").status_code == 404, url
    assert c.post(P + "sections/", {"project_id": p.pk, "name": "x"}, format="json").status_code == 404
    assert c.post(P + "tasks/", {"title": "x", "project_id": p.pk}, format="json").status_code == 404


def test_idor_label_filter(c, other):
    lab = lsrv.create_label(other, name="l")
    f = fsrv.create_filter(other, name="f", query="p1")
    for method, url in [("get", f"labels/{lab.pk}/"), ("patch", f"labels/{lab.pk}/"),
                        ("delete", f"labels/{lab.pk}/"), ("get", f"filters/{f.pk}/"),
                        ("patch", f"filters/{f.pk}/"), ("delete", f"filters/{f.pk}/"),
                        ("get", f"filters/{f.pk}/run/")]:
        assert getattr(c, method)(P + url, {"name": "x"}, format="json").status_code == 404, url
    assert c.post(P + "tasks/", {"title": "x", "label_ids": [lab.pk]}, format="json").status_code == 404
    assert c.get(f"{P}tasks/?view=label&label_id={lab.pk}").status_code == 404


def test_idor_checklist_item(c, other):
    t = tsrv.create_task(other, title="x")
    it = tsrv.add_checklist_item(other, t.pk, "a")
    assert c.patch(f"{P}checklist/{it.pk}/", {"done": True}, format="json").status_code == 404
    assert c.delete(f"{P}checklist/{it.pk}/").status_code == 404


def test_lists_isolated(c, other):
    tsrv.create_task(other, title="x", due_date=today())
    psrv.create_project(other, name="p")
    lsrv.create_label(other, name="l")
    for u in ("tasks/?view=today", "tasks/?view=all", "projects/", "labels/", "filters/", "trash/"):
        assert c.get(P + u).data == [], u
