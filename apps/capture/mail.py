"""E-posta -> görev. Hostile input: only allowed senders, authentication must pass, once per message."""
import email
import hashlib
import imaplib
import logging
import re
import uuid
from email import policy
from email.message import EmailMessage
from email.utils import parseaddr

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import MailPollState, ProcessedMail

log = logging.getLogger(__name__)
MAX_MESSAGES = 50
MAX_BYTES = 2 * 1024 * 1024
BAD = {"fail", "softfail", "permerror", "temperror"}
MECHS = ("spf", "dkim", "dmarc")
_RESULT = re.compile(r"\b(spf|dkim|dmarc)\s*=\s*([a-z]+)", re.I)


def auth_verdict(msg: EmailMessage) -> tuple[bool, str]:
    """(accepted, reason). Uses the topmost Authentication-Results (added by our own receiving MTA)."""
    headers = msg.get_all("Authentication-Results") or []
    if not headers:
        return False, "no_auth_results"
    results: dict[str, str] = {}
    for mech, res in _RESULT.findall(str(headers[0])):
        results.setdefault(mech.lower(), res.lower())
    if any(results.get(m) in BAD for m in MECHS):
        return False, "auth_fail"
    if not any(results.get(m) == "pass" for m in MECHS):
        return False, "auth_unverified"
    return True, "ok"


def sender_of(msg: EmailMessage) -> str:
    return parseaddr(str(msg.get("From", "")))[1].strip().lower()


def message_hash(msg: EmailMessage, raw: bytes) -> str:
    mid = str(msg.get("Message-ID", "")).strip()
    basis = f"{mid}|{sender_of(msg)}".encode() if mid else raw
    return hashlib.sha256(basis).hexdigest()


def _body(msg: EmailMessage) -> str:
    part = msg.get_body(preferencelist=("plain",))
    try:
        return (part.get_content() if part else "")[:5000].strip()
    except Exception:
        return ""


def owner():
    User = get_user_model()
    if settings.MAIL_OWNER_USERNAME:
        return User.objects.filter(username=settings.MAIL_OWNER_USERNAME, is_active=True).first()
    users = list(User.objects.filter(is_active=True)[:2])
    return users[0] if len(users) == 1 else None


def handle_message(raw: bytes) -> str:
    """Process one raw message; returns the recorded outcome. Idempotent by message hash."""
    from apps.tasks import services as tasks

    msg = email.message_from_bytes(raw, policy=policy.default)
    digest = message_hash(msg, raw)
    if ProcessedMail.objects.filter(message_hash=digest).exists():
        return "duplicate"
    if sender_of(msg) not in settings.MAIL_ALLOWED_SENDERS:
        outcome = "rejected_sender"
    else:
        ok, reason = auth_verdict(msg)
        user = owner() if ok else None
        if not ok:
            outcome = f"rejected_{reason}"[:20]
        elif user is None:
            outcome = "no_owner"
        else:
            subject = re.sub(r"\s+", " ", str(msg.get("Subject", ""))).strip()[:200] or "(konusuz)"
            task, _created = tasks.quick_add(user, subject, client_id=uuid.uuid5(uuid.NAMESPACE_URL, digest))
            body = _body(msg)
            if body and not task.description:
                tasks.update_task(user, task.pk, description=body)
            outcome = "created"
    try:
        with transaction.atomic():
            ProcessedMail.objects.create(message_hash=digest, outcome=outcome)
    except IntegrityError:
        return "duplicate"
    return outcome


def _record(status: str, error: str = "", created=0, rejected=0) -> None:
    st = MailPollState.get()
    st.last_run_at, st.last_status, st.last_error = timezone.now(), status, error[:120]
    st.created_total += created
    st.rejected_total += rejected
    st.save()


def poll() -> dict:
    """One IMAP pass. Credentials come only from settings (env). Never raises."""
    if not settings.MAIL_INGEST_ENABLED:
        _record("disabled")
        return {"status": "disabled"}
    if not (settings.MAIL_IMAP_HOST and settings.MAIL_IMAP_USER and settings.MAIL_IMAP_PASSWORD):
        _record("error", "MissingConfig")
        return {"status": "error"}
    created = rejected = 0
    try:
        with imaplib.IMAP4_SSL(settings.MAIL_IMAP_HOST, settings.MAIL_IMAP_PORT, timeout=30) as imap:
            imap.login(settings.MAIL_IMAP_USER, settings.MAIL_IMAP_PASSWORD)
            imap.select(settings.MAIL_IMAP_FOLDER)
            _typ, data = imap.search(None, "UNSEEN")
            for num in (data[0].split() if data and data[0] else [])[:MAX_MESSAGES]:
                _typ, parts = imap.fetch(num, "(BODY.PEEK[])")
                raw = next((p[1] for p in parts if isinstance(p, tuple)), b"")
                if not raw or len(raw) > MAX_BYTES:
                    continue
                outcome = handle_message(raw)
                created += outcome == "created"
                rejected += outcome.startswith("rejected")
                if outcome != "no_owner":
                    imap.store(num, "+FLAGS", "\\Seen")
    except Exception as exc:  # network/auth/protocol: record class only, never the message (may hold creds)
        log.warning("mail poll failed: %s", type(exc).__name__)
        _record("error", type(exc).__name__, created, rejected)
        return {"status": "error"}
    _record("ok", "", created, rejected)
    return {"status": "ok", "created": created, "rejected": rejected}
