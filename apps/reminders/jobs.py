"""django-q2 entry points (schedule created by migration 0002)."""
from __future__ import annotations

import logging

from django.core.mail import send_mail
from django.utils import timezone
from django.utils.translation import gettext as _

from . import selectors, services

logger = logging.getLogger(__name__)


def send_due_emails(now=None) -> int:
    """Send every due email reminder once (conditional update claims it before sending)."""
    now = now or timezone.now()
    sent = 0
    for rem in selectors.due_for_channel("email", now):
        if not rem.user.email:
            continue
        if not services.claim(rem.pk, "email"):
            continue  # another worker got it
        try:
            send_mail(_("Hatırlatma: %(title)s") % {"title": rem.task.title},
                      _("Görev: %(title)s") % {"title": rem.task.title}
                      + (f"\n{rem.task.due_date}" if rem.task.due_date else ""),
                      None, [rem.user.email])
            sent += 1
        except Exception:  # noqa: BLE001 - retry on the next tick
            logger.exception("reminder email failed (%s)", rem.pk)
            services.release(rem.pk, "email")
    return sent
