import gettext
import importlib.util
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse

ROOT = Path(settings.BASE_DIR)
spec = importlib.util.spec_from_file_location("i18n_tool", ROOT / "scripts" / "i18n.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


@pytest.mark.parametrize("lang", ["en", "ru"])
def test_no_missing_translations(lang):
    """Every {% trans %} / gettext string used by the UI has a non-empty en and ru translation."""
    assert tool.missing(lang) == []


@pytest.mark.parametrize("lang", ["en", "ru"])
def test_mo_is_compiled_and_matches_po(lang):
    mo = ROOT / "locale" / lang / "LC_MESSAGES" / "django.mo"
    assert mo.exists(), "run: python scripts/i18n.py compile"
    cat = gettext.GNUTranslations(mo.open("rb"))
    for msgid, msgstr in tool.read_po(tool.po_path(lang)).items():
        if msgstr:
            assert cat.gettext(msgid) == msgstr


def test_russian_not_identical_to_turkish_source():
    ru = tool.read_po(tool.po_path("ru"))
    same = [k for k, v in ru.items() if v == k and not k.startswith("%")]
    assert same == []


def test_ru_ui_is_translated(auth, user):
    from apps.tasks import services
    services.create_task(user, title="Test")
    auth.cookies[settings.LANGUAGE_COOKIE_NAME] = "ru"
    pages = ["ui:today", "ui:inbox", "ui:matrix", "ui:calendar", "ui:focus", "ui:filters", "ui:dashboard"]
    for name in pages:
        html = auth.get(reverse(name)).content.decode()
        assert 'lang="ru"' in html
        assert "Gelen Kutusu" not in html and "Входящие" in html, name
    assert "Сегодня" in auth.get(reverse("ui:today")).content.decode()


def test_login_page_language_switch(client):
    r = client.post(reverse("ui:set_language"), {"language": "en", "next": "/giris/"})
    assert r.status_code == 302 and client.cookies[settings.LANGUAGE_COOKIE_NAME].value == "en"
    assert "Sign in" in client.get("/giris/").content.decode()
    client.post(reverse("ui:set_language"), {"language": "ru", "next": "/giris/"})
    assert "Войти" in client.get("/giris/").content.decode()
