import io
from datetime import date

import pytest
from django.contrib.auth import get_user_model

from apps.activity.models import ActivityEvent
from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.labels.services import create_label
from apps.notes import selectors, services
from apps.notes.markdown import render
from apps.notes.models import Decision, Note
from apps.tasks import services as task_services

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return get_user_model().objects.create_user("a", password="x")


@pytest.fixture
def other():
    return get_user_model().objects.create_user("b", password="x")


def test_markdown_blocks_html_images_and_js_links():
    out = str(render('<script>alert(1)</script> ![i](http://x/y.png) [a](javascript:alert(1)) '
                     '[ok](https://example.com) **b**'))
    assert "<script" not in out and "<img" not in out and 'href="javascript' not in out
    assert 'href="https://example.com"' in out and "noopener" in out and "<strong>b</strong>" in out
    assert "<table" in str(render("a|b\n-|-\n1|2"))


def test_note_crud_limits_labels_and_search(user, other):
    lab = create_label(user, name="Önemli")
    n = services.create_note(user, title="Şirket Çağrısı", body="Toplantı notları",
                             label_ids=[lab.pk], pinned=True)
    assert n.pinned and list(n.labels.all()) == [lab]
    assert selectors.list_notes(user, q="cagri").count() == 1
    assert selectors.list_notes(user, q="onemli").count() == 1
    assert selectors.list_notes(user, label_id=lab.pk).count() == 1
    with pytest.raises(ValidationFailedError):
        services.create_note(user, body="x" * 20001)
    with pytest.raises(ValidationFailedError):
        services.create_note(user)
    with pytest.raises(ObjectNotFoundError):
        services.create_note(other, title="t", label_ids=[lab.pk])
    with pytest.raises(ObjectNotFoundError):
        selectors.get_note(other, n.pk)
    services.update_note(user, n.pk, archived=True)
    assert selectors.list_notes(user).count() == 0 and selectors.list_notes(user, archived=True).count() == 1


def test_note_links_soft_delete_and_undo(user, other):
    t = task_services.create_task(user, title="T")
    n = services.create_note(user, title="N", task_id=t.pk)
    assert n.task_id == t.pk
    with pytest.raises(ObjectNotFoundError):
        services.create_note(other, title="N", task_id=t.pk)
    services.delete_note(user, n.pk)
    assert Note.all_objects.filter(pk=n.pk).exists() and not selectors.list_notes(user).exists()
    from apps.activity import services as act
    act.undo(user, ActivityEvent.objects.get(verb="notes.note.delete").pk)
    assert selectors.list_notes(user).count() == 1


def test_decision_lifecycle_and_correction_logged(user):
    d = services.create_decision(user, what="Use SQLite", why="Simple", status="proposed")
    services.update_decision(user, d.pk, why="Simpler")  # not accepted: no event
    assert not ActivityEvent.objects.filter(verb="notes.decision.correct").exists()
    services.update_decision(user, d.pk, status="accepted")
    services.update_decision(user, d.pk, why="Simplest and local")
    ev = ActivityEvent.objects.get(verb="notes.decision.correct")
    assert ev.data["changes"]["why"] == {"from": "Simpler", "to": "Simplest and local"}
    assert ev.target_id == d.pk


def test_decision_limits_supersede_scoping(user, other):
    with pytest.raises(ValidationFailedError):
        services.create_decision(user, what="x" * 10001)
    with pytest.raises(ValidationFailedError):
        services.create_decision(user, what=" ")
    a = services.create_decision(user, what="A")
    b = services.create_decision(user, what="B")
    services.supersede_decision(user, a.pk, b.pk)
    a.refresh_from_db()
    assert a.status == "superseded" and a.superseded_by_id == b.pk
    with pytest.raises(ValidationFailedError):
        services.supersede_decision(user, a.pk, a.pk)
    with pytest.raises(ObjectNotFoundError):
        services.supersede_decision(other, a.pk, b.pk)
    with pytest.raises(ValidationFailedError):
        services.update_decision(user, b.pk, status="superseded")


def test_csv_export_escapes_formulas(user):
    services.create_decision(user, what="=HYPERLINK(\"http://evil\")", why="+1", alternatives="-2",
                             decided_by="@me", decided_on=date(2030, 1, 1))
    services.create_decision(user, what="normal; with semicolon")
    buf = io.StringIO()
    services.export_decisions_csv(user, buf)
    lines = buf.getvalue()
    assert "'=HYPERLINK" in lines and ";'+1;" in lines and ";'-2;" in lines and ";'@me" in lines
    assert '"normal; with semicolon"' in lines
    for row in lines.splitlines()[1:]:
        assert not any(c.startswith(("=", "+", "-", "@")) for c in row.split(";")[3:])


def test_search_combines_notes_and_decisions(user, other):
    services.create_note(user, title="Rapor", body="Çeyrek sonu")
    services.create_decision(user, what="Rapor formatı değişsin")
    services.create_note(other, title="Rapor gizli")
    res = selectors.search(user, "RAPOR")
    assert len(res["notes"]) == 1 and len(res["decisions"]) == 1
    kinds = {i["kind"] for i in selectors.search_items(user, "rapor")}
    assert kinds == {"note", "decision"}


def test_pages(client, user, other):
    client.force_login(user)
    assert client.get("/notes/").status_code == 200
    r = client.post("/notes/yeni/", {"title": "Hey", "body": "**x** <script>1</script>"})
    n = Note.objects.get()
    assert r.status_code == 302 and r["Location"] == f"/notes/{n.pk}/"
    html = client.get(f"/notes/{n.pk}/").content.decode()
    assert "<strong>x</strong>" in html and "<script>1" not in html
    assert "form-error" in client.post("/notes/yeni/", {"title": "", "body": ""}).content.decode()
    client.post(f"/notes/{n.pk}/pin/")
    assert Note.objects.get().pinned
    assert client.get(f"/notes/{n.pk}/duzenle/").status_code == 200
    client.post("/notes/decisions/new/", {"what": "Karar", "status": "accepted"})
    d = Decision.objects.get()
    assert client.get("/notes/decisions/").status_code == 200
    assert client.get(f"/notes/decisions/{d.pk}/").status_code == 200
    csv = client.get("/notes/decisions/export.csv")
    assert csv["Content-Type"].startswith("text/csv") and b"Karar" in csv.content
    client.force_login(other)
    for url in (f"/notes/{n.pk}/", f"/notes/{n.pk}/duzenle/", f"/notes/decisions/{d.pk}/"):
        assert client.get(url).status_code == 404
    assert client.post(f"/notes/{n.pk}/delete/").status_code == 404
    assert client.post(f"/notes/decisions/{d.pk}/delete/").status_code == 404


def test_palette_search_json_includes_notes(client, user):
    services.create_note(user, title="Gizli plan")
    client.force_login(user)
    items = client.get("/ui/ara.json", {"q": "gizli"}).json()["items"]
    assert any(i["kind"] == "note" for i in items)
