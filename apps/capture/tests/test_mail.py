from email.message import EmailMessage
from unittest import mock

import pytest

from apps.capture import mail
from apps.capture.models import MailPollState, ProcessedMail
from apps.tasks.models import Task

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def cfg(settings):
    settings.MAIL_ALLOWED_SENDERS = ["me@example.com"]
    settings.MAIL_INGEST_ENABLED = True
    settings.MAIL_IMAP_HOST, settings.MAIL_IMAP_USER, settings.MAIL_IMAP_PASSWORD = "imap.x", "u", "p"
    settings.MAIL_OWNER_USERNAME = ""


def make(subject="Rapor yaz yarın", sender="Me <me@example.com>", auth="mx; spf=pass; dkim=pass; dmarc=pass",
         mid="<1@x>", body="Ayrıntı metni") -> bytes:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = sender, "todo@example.com", subject
    if mid:
        m["Message-ID"] = mid
    if auth is not None:
        m["Authentication-Results"] = auth
    m.set_content(body)
    return m.as_bytes()


def test_accepts_authenticated_allowed_sender(user):
    assert mail.handle_message(make()) == "created"
    t = Task.objects.get()
    assert t.title.startswith("Rapor yaz") and t.due_date and t.description == "Ayrıntı metni"
    assert t.user == user


def test_processed_once(user):
    assert mail.handle_message(make()) == "created"
    assert mail.handle_message(make()) == "duplicate"
    assert Task.objects.count() == 1 and ProcessedMail.objects.count() == 1


@pytest.mark.parametrize("auth", ["mx; spf=fail; dkim=pass", "mx; dkim=fail", "mx; dmarc=fail", "mx; spf=softfail",  # noqa: E501
                                  "mx; spf=pass; dmarc=fail", None, "mx; spf=none"])
def test_rejects_failed_or_missing_auth(user, auth):
    assert mail.handle_message(make(auth=auth)).startswith("rejected")
    assert Task.objects.count() == 0


def test_rejects_unknown_sender(user):
    assert mail.handle_message(make(sender="evil@example.com")) == "rejected_sender"
    assert Task.objects.count() == 0


def test_rejected_message_not_reprocessed(user):
    mail.handle_message(make(sender="evil@example.com"))
    assert mail.handle_message(make(sender="evil@example.com")) == "duplicate"


def test_no_owner_when_ambiguous(user, other):
    assert mail.handle_message(make()) == "no_owner"


def test_owner_by_username(user, other, settings):
    settings.MAIL_OWNER_USERNAME = "intruder"
    mail.handle_message(make())
    assert Task.objects.get().user == other


def test_header_injection_in_subject_is_flattened(user):
    raw = make(subject="Başlık").replace(b"Subject: =?utf-8?q?Ba=C5=9Fl=C4=B1k?=",
                                         b"Subject: Baslik\r\n   devam   eden")
    assert b"devam" in raw
    mail.handle_message(raw)
    assert "\n" not in Task.objects.get().title


class FakeIMAP:
    boxes: list[bytes] = []
    instances: list = []

    def __init__(self, host, port, timeout=None):
        self.stored, FakeIMAP.instances = [], [*FakeIMAP.instances, self]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, u, p):
        return "OK", []

    def select(self, f):
        return "OK", []

    def search(self, charset, crit):
        return "OK", [b" ".join(str(i + 1).encode() for i in range(len(self.boxes)))]

    def fetch(self, num, spec):
        return "OK", [(b"1 (BODY[] {1}", self.boxes[int(num) - 1]), b")"]

    def store(self, num, op, flag):
        self.stored.append(num)


def test_poll_creates_tasks_and_marks_seen(user):
    FakeIMAP.boxes = [make(mid="<a@x>"), make(mid="<b@x>", sender="evil@example.com")]
    with mock.patch("apps.capture.mail.imaplib.IMAP4_SSL", FakeIMAP):
        res = mail.poll()
    assert res == {"status": "ok", "created": 1, "rejected": 1}
    st = MailPollState.get()
    assert (st.last_status, st.created_total, st.rejected_total) == ("ok", 1, 1)
    assert FakeIMAP.instances[-1].stored == [b"1", b"2"]


def test_poll_disabled_by_default_flag(settings, user):
    settings.MAIL_INGEST_ENABLED = False
    with mock.patch("apps.capture.mail.imaplib.IMAP4_SSL") as conn:
        assert mail.poll() == {"status": "disabled"}
    conn.assert_not_called()


def test_poll_error_is_masked(user):
    with mock.patch("apps.capture.mail.imaplib.IMAP4_SSL", side_effect=OSError("login p failed secret")):
        assert mail.poll() == {"status": "error"}
    st = MailPollState.get()
    assert st.last_error == "OSError" and "secret" not in st.last_error
