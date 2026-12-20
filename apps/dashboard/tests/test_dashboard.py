import json
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.core.errors import ObjectNotFoundError
from apps.dashboard import registry, selectors, services
from apps.tasks import services as task_services

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return get_user_model().objects.create_user("a", password="x")


@pytest.fixture
def other():
    return get_user_model().objects.create_user("b", password="x")


def test_registry_has_builtin_widgets_and_flag_gating(settings):
    keys = {w.key for w in registry.all_widgets()}
    assert {"today", "overdue", "deadlines", "notes", "focus"} <= keys

    @registry.register("flagged_w", "F", template="dashboard/widgets/week.html", flag="dash_test")
    def _f(user, today):
        return {"bars": []}
    try:
        assert registry.get("flagged_w") is None
        settings.FEATURE_DASH_TEST = True
        assert registry.get("flagged_w") is not None
    finally:
        registry._REGISTRY.pop("flagged_w")


def test_normalize_drops_unknown_duplicates_and_bad_sizes():
    out = services.normalize([{"key": "today", "size": "x"}, {"key": "today", "size": "s"},
                              {"key": "nope"}, "junk", {"key": "focus", "size": "l"}])
    assert out == [{"key": "today", "size": "m"}, {"key": "focus", "size": "s"}]


def test_default_context_has_all_widgets(user):
    t = timezone.localdate()
    task_services.create_task(user, title="Bugünkü", due_date=t)
    task_services.create_task(user, title="Geçmiş", due_date=t - timedelta(days=2))
    task_services.create_task(user, title="Sonlu", deadline=t + timedelta(days=3))
    ctx = services.build_context(user, t)
    data = {w["key"]: w["data"] for w in ctx["widgets"]}
    assert [x.title for x in data["today"]["tasks"]] == ["Bugünkü"]
    assert [x.title for x in data["overdue"]["tasks"]] == ["Geçmiş"]
    assert [x.title for x in data["deadlines"]["tasks"]] == ["Sonlu"]
    assert ctx["layout"] is None and ctx["addable"] == []


def test_save_default_switch_delete_layouts(user, other):
    a = services.save_layout(user, [{"key": "week", "size": "l"}, {"key": "today", "size": "s"}])
    assert a.is_default and [i["key"] for i in a.layout] == ["week", "today"]
    b = services.save_layout(user, [{"key": "notes", "size": "m"}], name="Notlar")
    assert not b.is_default
    services.set_default(user, b.pk)
    assert selectors.default_layout(user).pk == b.pk and not selectors.get_layout(user, a.pk).is_default
    ctx = services.build_context(user, timezone.localdate())
    assert [w["key"] for w in ctx["widgets"]] == ["notes"]
    assert {x["key"] for x in ctx["addable"]} >= {"today", "week"}
    assert services.build_context(user, timezone.localdate(), a.pk)["layout"].pk == a.pk
    with pytest.raises(ObjectNotFoundError):
        services.set_default(other, a.pk)
    with pytest.raises(ObjectNotFoundError):
        services.delete_layout(other, a.pk)
    services.delete_layout(user, a.pk)
    assert len(selectors.list_layouts(user)) == 1
    # other user cannot see/choose it
    assert services.build_context(other, timezone.localdate(), b.pk)["layout"] is None


def test_page_and_endpoints(client, user, other):
    client.force_login(user)
    html = client.get("/pano/").content.decode()
    assert 'id="dash-grid"' in html and 'data-key="today"' in html and "data-handle" in html
    r = client.post("/dashboard/layout/", json.dumps({"items": [{"key": "stats", "size": "l"}]}),
                    content_type="application/json")
    lid = r.json()["layout_id"]
    html = client.get("/pano/").content.decode()
    assert 'data-key="stats"' in html and 'data-key="today"' not in html
    assert client.post("/dashboard/layout/", "not json", content_type="application/json").status_code == 400
    r = client.post("/dashboard/layout/", json.dumps({"items": [], "name": "Ikinci", "default": True}),
                    content_type="application/json")
    assert r.json()["ok"]
    assert client.get("/dashboard/layout/").status_code == 405
    client.force_login(other)
    assert client.post(f"/dashboard/layout/{lid}/default/").status_code == 404
    assert client.post(f"/dashboard/layout/{lid}/delete/").status_code == 404
    assert client.post("/dashboard/layout/", json.dumps({"items": [], "layout_id": lid}),
                       content_type="application/json").status_code == 404
    client.force_login(user)
    assert client.post(f"/dashboard/layout/{lid}/delete/").json()["ok"]


def test_dashboard_js_bundle_has_pointer_and_keyboard_handlers():
    from pathlib import Path

    from django.conf import settings
    js = (Path(settings.BASE_DIR) / "static" / "js" / "app.js").read_text(encoding="utf-8")
    assert "pointerdown" in js and "ArrowUp" in js and "/reminders/due/" in js


def test_weekly_review_and_daily_plan(client, user, other):
    from apps.dashboard import review
    t = timezone.localdate()
    late = task_services.create_task(user, title="Geç", due_date=t - timedelta(days=3), priority=2)
    p1 = task_services.create_task(user, title="Acil", due_date=t, priority=1, estimate_min=120)
    big = task_services.create_task(user, title="Büyük", due_date=t, priority=3, estimate_min=400)
    undated = task_services.create_task(user, title="Tarihsiz")
    task_services.create_task(other, title="Başkası", due_date=t - timedelta(days=9))
    from apps.tasks.models import Task
    Task.objects.filter(pk=undated.pk).update(updated_at=timezone.now() - timedelta(days=20))
    data = review.weekly_review(user, t, timezone.now())
    assert [x.title for x in data["overdue"]] == ["Geç"]
    assert [x.title for x in data["undated"]] == ["Tarihsiz"]
    assert [x.title for x in data["stale"]] == ["Tarihsiz"]
    plan = review.daily_plan(user, t, capacity=180)
    assert [x.pk for x in plan["tasks"]] == [p1.pk, late.pk] and plan["minutes"] == 150
    assert [x.pk for x in plan["skipped"]] == [big.pk]
    client.force_login(user)
    html = client.get("/dashboard/haftalik/").content.decode()
    assert "Tarihsiz" in html and "Başkası" not in html and 'data-action="myday"' in html
