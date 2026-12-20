import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts import selectors, services
from apps.accounts.middleware import UserPreferencesMiddleware
from apps.core.errors import ValidationFailedError
from apps.core.models import SiteConfiguration

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return get_user_model().objects.create_user("ayse", password="pw-12345-x")


@pytest.fixture
def auth(client, user):
    client.force_login(user)
    return client


def _code(device):
    t = TOTP(bytes.fromhex(device.key), device.step, device.t0, device.digits, device.drift)
    return f"{t.token():06d}"


def test_profile_created_lazily_and_saved(auth, user):
    r = auth.post(reverse("accounts:profile_save"), {
        "language": "ru", "timezone": "Europe/Istanbul", "default_reminder_time": "08:30",
        "channel_push": "on"})
    assert r.status_code == 302
    p = selectors.get_profile(user)
    assert (p.language, p.timezone, p.default_reminder_time.hour, p.channel_push, p.channel_inapp) == (
        "ru", "Europe/Istanbul", 8, True, False)
    assert r.cookies["django_language"].value == "ru"


def test_invalid_timezone_rejected(auth, user):
    auth.post(reverse("accounts:profile_save"), {"language": "tr", "timezone": "Mars/Base",
                                                   "default_reminder_time": "08:30"})
    assert selectors.get_profile(user).timezone != "Mars/Base"
    with pytest.raises(ValidationFailedError):
        services.update_profile(user, language="tr", timezone="Mars/Base",
                                default_reminder_time="08:30", channel_inapp=True,
                                channel_push=False, channel_email=False)


def test_middleware_activates_timezone_and_language(rf, user):
    p = selectors.get_profile(user)
    p.timezone, p.language = "Asia/Tokyo", "en"
    p.save()
    seen = {}

    def view(request):
        from django.http import HttpResponse
        from django.utils import translation
        seen["tz"] = str(timezone.get_current_timezone())
        seen["lang"] = translation.get_language()
        return HttpResponse("ok")
    req = rf.get("/")
    req.user = user
    UserPreferencesMiddleware(view)(req)
    assert seen == {"tz": "Asia/Tokyo", "lang": "en"}
    assert str(timezone.get_current_timezone()) == "UTC"  # deactivated afterwards


def test_picker_saves_to_profile(auth, user):
    auth.post("/dil/", {"language": "en", "next": "/"})
    assert selectors.get_profile(user).language == "en"


def test_picker_works_anonymously(client):
    r = client.post("/dil/", {"language": "en", "next": "/giris/"})
    assert r.status_code == 302


def test_app_name_superuser_only(auth, user):
    auth.post(reverse("accounts:app_name"), {"app_name": "Hacked"})
    assert SiteConfiguration.get().app_name == "Todo"
    user.is_superuser = True
    user.save()
    auth.post(reverse("accounts:app_name"), {"app_name": "Benim Todo"})
    assert SiteConfiguration.get().app_name == "Benim Todo"
    assert b"Benim Todo" in auth.get(reverse("accounts:settings")).content


def test_app_name_hidden_for_normal_user(auth):
    assert b'name="app_name"' not in auth.get(reverse("accounts:settings")).content


def test_password_change_keeps_session(auth, user):
    r = auth.post(reverse("accounts:password"), {"old_password": "pw-12345-x",
                                                  "new_password1": "Yeni-parola-98!", "new_password2": "Yeni-parola-98!"})  # noqa: E501
    assert r.status_code == 302
    user.refresh_from_db()
    assert user.check_password("Yeni-parola-98!")
    assert auth.get(reverse("accounts:settings")).status_code == 200


def test_password_change_wrong_old(auth, user):
    r = auth.post(reverse("accounts:password"), {"old_password": "nope", "new_password1": "Yeni-parola-98!",
                                                  "new_password2": "Yeni-parola-98!"})
    assert r.status_code == 200
    user.refresh_from_db()
    assert user.check_password("pw-12345-x")


def test_settings_requires_login(client):
    assert client.get(reverse("accounts:settings"))["Location"].startswith("/giris/")


def test_totp_setup_shows_qr_secret_and_recovery_codes(auth, user):
    auth.post(reverse("accounts:totp_start"))
    page = auth.get(reverse("accounts:totp_setup")).content.decode()
    assert "<svg" in page and services.secret_key(selectors.pending_totp_device(user)) in page
    assert not selectors.has_two_factor(user)
    bad = auth.post(reverse("accounts:totp_confirm"), {"token": "000000"})
    assert bad.status_code == 302 and not selectors.has_two_factor(user)
    device = selectors.pending_totp_device(user)
    r = auth.post(reverse("accounts:totp_confirm"), {"token": _code(device)})
    assert r.status_code == 200 and selectors.has_two_factor(user)
    assert len(r.context["codes"]) == 8


def test_login_without_totp_is_unchanged(client, user):
    r = client.post("/giris/", {"username": "ayse", "password": "pw-12345-x"})
    assert r.status_code == 302 and r["Location"] == "/"
    assert client.get("/bugun/").status_code == 200


def test_login_with_totp_requires_code(client, user):
    device = TOTPDevice.objects.create(user=user, name="d", confirmed=True)
    r = client.post("/giris/", {"username": "ayse", "password": "pw-12345-x"})
    assert r.status_code == 302 and r["Location"] == reverse("accounts:login_2fa")
    assert client.get("/bugun/").status_code == 302  # not logged in yet
    bad = client.post(reverse("accounts:login_2fa"), {"token": "123456"})
    assert bad.status_code == 401
    ok = client.post(reverse("accounts:login_2fa"), {"token": _code(device)})
    assert ok.status_code == 302 and ok["Location"] == "/"
    assert client.get("/bugun/").status_code == 200


def test_2fa_page_without_password_step_redirects(client):
    assert client.get(reverse("accounts:login_2fa"))["Location"] == "/giris/"


def test_2fa_attempts_are_limited(client, user):
    device = TOTPDevice.objects.create(user=user, name="d", confirmed=True)
    client.post("/giris/", {"username": "ayse", "password": "pw-12345-x"})
    for _i in range(5):
        client.post(reverse("accounts:login_2fa"), {"token": "111111"})
    r = client.post(reverse("accounts:login_2fa"), {"token": _code(device)})
    assert r.status_code == 302 and r["Location"] == "/giris/"


def test_recovery_code_works_once(client, user):
    TOTPDevice.objects.create(user=user, name="d", confirmed=True)
    codes = services._new_recovery_codes(user)
    client.post("/giris/", {"username": "ayse", "password": "pw-12345-x"})
    assert client.post(reverse("accounts:login_2fa"), {"token": codes[0]}).status_code == 302
    client.post("/cikis/")
    client.post("/giris/", {"username": "ayse", "password": "pw-12345-x"})
    assert client.post(reverse("accounts:login_2fa"), {"token": codes[0]}).status_code == 401


def test_disable_totp_needs_password(auth, user):
    TOTPDevice.objects.create(user=user, name="d", confirmed=True)
    auth.post(reverse("accounts:totp_disable"), {"password": "wrong"})
    assert selectors.has_two_factor(user)
    auth.post(reverse("accounts:totp_disable"), {"password": "pw-12345-x"})
    assert not selectors.has_two_factor(user)


def test_axes_locks_even_correct_password(client, user):
    for _i in range(3):
        client.post("/giris/", {"username": "ayse", "password": "bad"})
    r = client.post("/giris/", {"username": "ayse", "password": "pw-12345-x"})
    assert r.status_code == 429
    assert client.get("/bugun/").status_code == 302


def test_lockout_is_per_user_and_resettable(client, user):
    for _i in range(3):
        client.post("/giris/", {"username": "ayse", "password": "bad"})
    call_command("axes_reset")
    assert client.post("/giris/", {"username": "ayse", "password": "pw-12345-x"}).status_code == 302
