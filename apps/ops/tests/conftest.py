import pytest
from django.contrib.auth import get_user_model

from apps.ops import backup


@pytest.fixture
def backup_env(settings, tmp_path):
    settings.DATA_DIR = tmp_path
    settings.BACKUP_DIR = tmp_path / "backups"
    settings.BACKUP_KEY = backup.new_key()
    settings.BACKUP_KEEP = 2
    return settings


@pytest.fixture
def staff(db):
    return get_user_model().objects.create_user("admin", password="pw", is_staff=True)
