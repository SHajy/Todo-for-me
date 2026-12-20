import json
import logging
from urllib.parse import urlsplit

from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext as _
from pywebpush import WebPushException, webpush

from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.core.scoping import scoped

from . import vapid
from .models import PushSubscription

log = logging.getLogger(__name__)
GONE = (404, 410)


def subscribe(user, *, endpoint, p256dh, auth, user_agent="") -> PushSubscription:
    parts = urlsplit(endpoint or "")
    if parts.scheme != "https" or not parts.hostname:
        raise ValidationFailedError(_("Geçersiz bildirim adresi"))
    if not p256dh or not auth or len(endpoint) > 2000:
        raise ValidationFailedError(_("Eksik abonelik anahtarı"))
    sub, _created = PushSubscription.objects.update_or_create(
        endpoint=endpoint,
        defaults={"user": user, "p256dh": p256dh[:200], "auth": auth[:100], "active": True,
                  "last_error": "", "user_agent": (user_agent or "")[:200]})
    return sub


def unsubscribe(user, endpoint: str) -> None:
    n, _x = scoped(PushSubscription.objects.filter(endpoint=endpoint), user).delete()
    if not n:
        raise ObjectNotFoundError("subscription")


def remove_subscription(user, sub_id: int) -> None:
    n, _x = scoped(PushSubscription.objects.filter(pk=sub_id), user).delete()
    if not n:
        raise ObjectNotFoundError("subscription")


def _deliver(sub: PushSubscription, payload: str) -> bool:
    key = vapid.private_key()
    try:
        webpush({"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=payload, vapid_private_key=key,
                vapid_claims={"sub": settings.VAPID_CONTACT}, ttl=3600, timeout=10)
    except WebPushException as exc:
        status = getattr(exc.response, "status_code", None)
        sub.last_error = f"HTTP {status}" if status else "push error"
        if status in GONE:
            sub.active = False
        sub.save(update_fields=["last_error", "active", "updated_at"])
        log.warning("push failed for subscription %s: %s", sub.pk, sub.last_error)  # never log endpoint/body
        return False
    except Exception:  # network, bad key, ... -> masked
        sub.last_error = "send error"
        sub.save(update_fields=["last_error", "updated_at"])
        log.warning("push failed for subscription %s: send error", sub.pk)
        return False
    sub.last_success_at, sub.last_error = timezone.now(), ""
    sub.save(update_fields=["last_success_at", "last_error", "updated_at"])
    return True


def send_push(user, title: str, body: str = "", url: str = "/") -> int:
    """Send to every active device of `user`. Returns number delivered. Safe to call when unconfigured."""
    if not vapid.configured():
        return 0
    if not url.startswith("/"):
        url = "/"
    payload = json.dumps({"title": title[:120], "body": body[:300], "url": url})
    subs = scoped(PushSubscription.objects.filter(active=True), user)
    return sum(1 for s in subs if _deliver(s, payload))
