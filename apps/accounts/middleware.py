"""Per-request language (from profile) and timezone activation. Storage stays UTC."""
from django.conf import settings
from django.utils import timezone, translation

from . import selectors


class UserPreferencesMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        zone = None
        if user is not None and user.is_authenticated:
            profile = selectors.get_profile(user)
            zone = selectors.zone_or_none(profile.timezone)
            if not request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME):  # picker cookie wins on this device
                translation.activate(profile.language)
                request.LANGUAGE_CODE = profile.language
        if zone is not None:
            timezone.activate(zone)
        else:
            timezone.deactivate()
        try:
            return self.get_response(request)
        finally:
            timezone.deactivate()
