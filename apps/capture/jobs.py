"""django-q2 entry points (schedule created by migration 0002)."""
from . import mail


def poll_mail() -> dict:
    return mail.poll()
