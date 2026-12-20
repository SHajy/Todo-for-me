import re
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.projects import services as project_services
from apps.tasks import services
from apps.tasks.models import Task

PAGES = ["ui:inbox", "ui:today", "ui:upcoming", "ui:matrix", "ui:calendar", "ui:dashboard",
         "ui:focus", "ui:search", "ui:trash", "ui:filters"]
INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)(?![^>]*type=\"application/json\")[^>]*>", re.I)


@pytest.mark.parametrize("name", PAGES)
def test_login_required(client, name):
    r = client.get(reverse(name))
    assert r.status_code == 302 and r["Location"].startswith("/giris/")


def test_login_page_renders(client):
    r = client.get("/giris/")
    assert r.status_code == 200 and b"csrfmiddlewaretoken" in r.content


@pytest.mark.parametrize("name", PAGES)
def test_pages_render_empty(auth, name):
    r = auth.get(reverse(name))
    assert r.status_code == 200
    html = r.content.decode()
    assert not INLINE_SCRIPT.search(html), "inline <script> found"
    assert "hx-headers" in html and 'id="app-data"' in html


def test_pages_render_with_data(auth, user):
    today = timezone.localdate()
    proj = project_services.create_project(user, name="İş")
    services.create_task(user, title="Gecikmiş iş", due_date=today - timedelta(days=2), priority=1)
    t = services.create_task(user, title="Bugünkü", due_date=today, project_id=proj.id)
    services.create_task(user, title="Yarın", due_date=today + timedelta(days=1))
    deleted = services.create_task(user, title="Silinmiş")
    services.delete_task(user, deleted.id)
    for name in PAGES:
        assert auth.get(reverse(name)).status_code == 200, name
    html = auth.get(reverse("ui:today")).content.decode()
    assert "Gecikmiş iş" in html and "Hepsini bugüne taşı" in html
    assert "Silinmiş" in auth.get(reverse("ui:trash")).content.decode()
    assert auth.get(reverse("ui:project", args=[proj.id])).status_code == 200
    assert auth.get(reverse("ui:project", args=[proj.id]) + "?gorunum=board").status_code == 200
    assert auth.get(reverse("ui:calendar") + "?gorunum=hafta").status_code == 200
    assert auth.get(reverse("ui:focus") + f"?gorev={t.id}").status_code == 200
    assert auth.get(reverse("ui:task_page", args=[t.id])).status_code == 200
    assert "Bugünkü" in auth.get(reverse("ui:search") + "?q=bugunku").content.decode()


def test_project_of_other_user_404(auth, other):
    p = project_services.create_project(other, name="Gizli")
    assert auth.get(reverse("ui:project", args=[p.id])).status_code == 404


def test_first_login_creates_exactly_three_samples(client, user):
    assert not Task.objects.filter(user=user).exists()
    r = client.post("/giris/", {"username": "ayse", "password": "pw-12345-x"})
    assert r.status_code == 302
    assert Task.objects.filter(user=user).count() == 3
    client.post("/cikis/")
    client.post("/giris/", {"username": "ayse", "password": "pw-12345-x"})
    assert Task.objects.filter(user=user).count() == 3


def test_detail_panel_and_save(auth, user):
    t = services.create_task(user, title="Eski")
    assert "Eski" in auth.get(reverse("ui:task_detail", args=[t.id])).content.decode()
    r = auth.post(reverse("ui:task_save", args=[t.id]), {"title": "Yeni", "priority": "2",
                                                          "due_date": "2030-01-05"})
    assert r.status_code == 200 and "todo:changed" in r["HX-Trigger"]
    t.refresh_from_db()
    assert t.title == "Yeni" and t.priority == 2 and str(t.due_date) == "2030-01-05"
    r = auth.post(reverse("ui:task_save", args=[t.id]), {"title": " "})
    assert "form-error" in r.content.decode()


def test_task_actions_json(auth, user):
    t = services.create_task(user, title="A", due_date=timezone.localdate())
    url = lambda a: reverse("ui:task_action", args=[t.id, a])  # noqa: E731
    r = auth.post(url("snooze"))
    assert r.json()["ok"] and r.json()["undo"]["action"] == "setdue"
    t.refresh_from_db()
    assert t.due_date == timezone.localdate() + timedelta(days=1)
    assert auth.post(url("setdue"), {"to": r.json()["undo"]["to"]}).json()["ok"]
    assert auth.post(url("complete")).json()["undo"]["action"] == "uncomplete"
    assert auth.post(url("complete")).status_code == 409
    assert auth.post(url("uncomplete")).json()["ok"]
    assert auth.post(url("delete")).json()["undo"]["action"] == "restore"
    assert auth.post(url("restore")).json()["ok"]
    assert auth.post(url("nope")).status_code == 400
    assert auth.get(url("complete")).status_code == 405


def test_move_priority_and_focus(auth, user):
    t = services.create_task(user, title="M", priority=4)
    assert auth.post(reverse("ui:task_action", args=[t.id, "move"]), {"priority": "1"}).json()["ok"]
    assert auth.post(reverse("ui:task_action", args=[t.id, "move"]), {"priority": "9"}).status_code == 400
    assert auth.post(reverse("ui:task_action", args=[t.id, "focus"]), {"seconds": "600"}).json()["ok"]
    assert auth.post(reverse("ui:task_action", args=[t.id, "focus"]), {"seconds": "60"}).json()["ok"]
    t.refresh_from_db()
    assert t.priority == 1 and t.focus_seconds == 660


def test_other_users_task_is_404(auth, other):
    t = services.create_task(other, title="X")
    assert auth.post(reverse("ui:task_action", args=[t.id, "complete"])).status_code == 404
    assert auth.get(reverse("ui:task_detail", args=[t.id])).status_code == 404


def test_board_move_changes_section(auth, user):
    proj = project_services.create_project(user, name="P")
    sec = project_services.create_section(user, proj.id, "Doing")
    t = services.create_task(user, title="K", project_id=proj.id)
    assert auth.post(reverse("ui:task_action", args=[t.id, "board"]), {"section_id": sec.id}).json()["ok"]
    t.refresh_from_db()
    assert t.section_id == sec.id


def test_quick_add_idempotent(auth, user):
    cid = "6f1c1e0e-5a53-4a0e-9f0a-2f7a5b1c9d11"
    r1 = auth.post(reverse("ui:quick_add"), {"text": "yarın rapor yaz !1", "client_id": cid}).json()
    r2 = auth.post(reverse("ui:quick_add"), {"text": "yarın rapor yaz !1", "client_id": cid}).json()
    assert r1["created"] and not r2["created"]
    assert Task.objects.filter(user=user).count() == 1
    assert auth.post(reverse("ui:quick_add"), {"text": "  "}).status_code == 400


def test_quick_preview_badges(auth):
    r = auth.get(reverse("ui:quick_preview"), {"text": "rapor yaz yarın !1 @acil"})
    html = r.content.decode()
    assert r.status_code == 200 and "badge" in html and "@acil" in html
    assert auth.get(reverse("ui:quick_preview"), {"text": ""}).content.strip() == b""


def test_counts_json_and_search_json(auth, user):
    services.create_task(user, title="Alışveriş listesi")
    assert auth.get(reverse("ui:counts")).json()["inbox"] == 1
    items = auth.get(reverse("ui:search_json"), {"q": "alisveris"}).json()["items"]
    assert items and items[0]["label"] == "Alışveriş listesi"


def test_filter_run_and_error(auth, user):
    from apps.filters import services as fs
    good = fs.create_filter(user, name="P1", query="p1")
    from apps.filters.models import SavedFilter
    bad = SavedFilter.objects.create(user=user, name="Bozuk", query="((")
    assert auth.get(reverse("ui:filter_run", args=[good.id])).status_code == 200
    assert "form-error" in auth.get(reverse("ui:filter_run", args=[bad.id])).content.decode()


def test_manage_forms(auth, user):
    r = auth.post(reverse("ui:project_create"), {"name": "Yeni", "color": "#112233"})
    assert r.status_code == 302 and "/projeler/" in r["Location"]
    assert auth.post(reverse("ui:label_create"), {"name": "acil"}).status_code == 302
    assert auth.post(reverse("ui:filter_create"), {"name": "F", "query": "p1"}).status_code == 302
