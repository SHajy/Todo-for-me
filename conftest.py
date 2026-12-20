import pytest
from django.contrib.auth import get_user_model


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user("owner", password="pw")


@pytest.fixture
def other(db):
    return get_user_model().objects.create_user("intruder", password="pw")
