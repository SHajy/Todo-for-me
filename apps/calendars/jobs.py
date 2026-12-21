"""django-q2 entry points (schedule created by migration 0002)."""
from django.contrib.auth import get_user_model

from . import services


def generate_all() -> int:
    n = 0
    for user in get_user_model().objects.filter(pk__in=list(services.users_with_rules())):
        n += len(services.generate_deadline_tasks(user))
    return n
