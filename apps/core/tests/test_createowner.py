import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command


def test_creates_owner(db):
    call_command("createowner", "--username", "ben", "--password", "s3cret-pw")
    u = get_user_model().objects.get(username="ben")
    assert u.is_superuser and u.check_password("s3cret-pw")


def test_refuses_second_owner(db):
    call_command("createowner", "--username", "a", "--password", "x")
    with pytest.raises(CommandError):
        call_command("createowner", "--username", "b", "--password", "y")


def test_prompts_when_missing(db, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *_: "prompted")
    monkeypatch.setattr("apps.core.management.commands.createowner.getpass", lambda *_: "pw12345")
    call_command("createowner")
    assert get_user_model().objects.filter(username="prompted").exists()


def test_empty_rejected(db, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *_: "")
    with pytest.raises(CommandError):
        call_command("createowner", "--password", "x")
