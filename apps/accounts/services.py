import base64
import time

import qrcode
import qrcode.image.svg
from django.contrib.auth import BACKEND_SESSION_KEY, login, update_session_auth_hash
from django.utils.translation import gettext as _
from django_otp import devices_for_user
from django_otp import login as otp_login
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.core.errors import ValidationFailedError
from apps.core.models import SiteConfiguration

from . import selectors
from .models import Profile

PENDING_KEY = "pre_2fa"
PENDING_TTL = 300
MAX_ATTEMPTS = 5
RECOVERY_CODES = 8


# ---- profile -------------------------------------------------------------------------
def update_profile(user, *, language, timezone, default_reminder_time, channel_inapp, channel_push,
                   channel_email) -> Profile:
    if language not in dict(Profile.LANGUAGES):
        raise ValidationFailedError(_("Geçersiz dil"))
    if selectors.zone_or_none(timezone) is None:
        raise ValidationFailedError(_("Geçersiz saat dilimi"))
    p = selectors.get_profile(user)
    p.language, p.timezone, p.default_reminder_time = language, timezone, default_reminder_time
    p.channel_inapp, p.channel_push, p.channel_email = channel_inapp, channel_push, channel_email
    p.save()
    return p


def set_language(user, language: str) -> None:
    if user.is_authenticated and language in dict(Profile.LANGUAGES):
        p = selectors.get_profile(user)
        if p.language != language:
            p.language = language
            p.save(update_fields=["language"])


def set_app_name(user, name: str) -> SiteConfiguration:
    if not user.is_superuser:
        raise ValidationFailedError(_("Uygulama adını yalnızca yönetici değiştirebilir"))
    name = (name or "").strip()
    if not name or len(name) > 60:
        raise ValidationFailedError(_("Uygulama adı 1-60 karakter olmalı"))
    conf = SiteConfiguration.get()
    conf.app_name = name
    conf.save()
    return conf


def change_password(request, form) -> None:
    user = form.save()
    update_session_auth_hash(request, user)


# ---- TOTP ----------------------------------------------------------------------------
def secret_key(device: TOTPDevice) -> str:
    return base64.b32encode(bytes.fromhex(device.key)).decode().rstrip("=")


def qr_svg(url: str) -> str:
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    return img.to_string(encoding="unicode")


def start_totp(user) -> TOTPDevice:
    if selectors.has_two_factor(user):
        raise ValidationFailedError(_("İki adımlı doğrulama zaten açık"))
    TOTPDevice.objects.filter(user=user, confirmed=False).delete()
    return TOTPDevice.objects.create(user=user, name="default", confirmed=False)


def confirm_totp(user, token: str) -> list[str]:
    """Returns one-time recovery codes (shown once)."""
    device = selectors.pending_totp_device(user)
    if device is None or not device.verify_token((token or "").strip().replace(" ", "")):
        raise ValidationFailedError(_("Kod geçersiz"))
    device.confirmed = True
    device.save(update_fields=["confirmed"])
    return _new_recovery_codes(user)


def _new_recovery_codes(user) -> list[str]:
    StaticDevice.objects.filter(user=user).delete()
    dev = StaticDevice.objects.create(user=user, name="recovery", confirmed=True)
    codes = [StaticToken.random_token() for _i in range(RECOVERY_CODES)]
    StaticToken.objects.bulk_create([StaticToken(device=dev, token=c) for c in codes])
    return codes


def disable_totp(user, password: str) -> None:
    if not user.check_password(password or ""):
        raise ValidationFailedError(_("Parola hatalı"))
    TOTPDevice.objects.filter(user=user).delete()
    StaticDevice.objects.filter(user=user).delete()


# ---- two-step login ------------------------------------------------------------------
def begin_two_factor(request, user, next_url: str) -> None:
    request.session[PENDING_KEY] = {"uid": user.pk, "backend": getattr(user, "backend", None)
                                    or "django.contrib.auth.backends.ModelBackend",
                                    "next": next_url, "ts": int(time.time()), "fails": 0}


def pending_user(request):
    from django.contrib.auth import get_user_model
    data = request.session.get(PENDING_KEY)
    if not data or time.time() - data["ts"] > PENDING_TTL or data["fails"] >= MAX_ATTEMPTS:
        request.session.pop(PENDING_KEY, None)
        return None
    return get_user_model().objects.filter(pk=data["uid"], is_active=True).first()


def finish_two_factor(request, token: str) -> str | None:
    """Returns the next URL on success, None on a wrong code."""
    user = pending_user(request)
    if user is None:
        raise ValidationFailedError(_("Oturum süresi doldu, yeniden giriş yapın"))
    data = request.session[PENDING_KEY]
    token = (token or "").strip().replace(" ", "").lower()
    device = next((d for d in devices_for_user(user, confirmed=True) if d.verify_token(token)), None)
    if device is None:
        data["fails"] += 1
        request.session[PENDING_KEY] = data
        return None
    request.session.pop(PENDING_KEY, None)
    login(request, user, backend=data["backend"])
    otp_login(request, device)
    request.session[BACKEND_SESSION_KEY] = data["backend"]
    return data["next"]
