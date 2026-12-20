from urllib.parse import urlsplit

from apps.core.scoping import scoped

from .models import PushSubscription


def list_subscriptions(user, *, only_active=False):
    qs = scoped(PushSubscription.objects.all(), user)
    return qs.filter(active=True) if only_active else qs


def mask_endpoint(endpoint: str) -> str:
    """The endpoint path is a bearer secret; show the push service host only."""
    return urlsplit(endpoint).hostname or "?"
