import pytest
from django.contrib.auth import get_user_model


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user("ayse", password="pw-12345-x")


@pytest.fixture
def other(db):
    return get_user_model().objects.create_user("mehmet", password="pw-12345-x")


@pytest.fixture
def auth(client, user):
    client.force_login(user)
    return client
