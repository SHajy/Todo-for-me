from zoneinfo import ZoneInfo, available_timezones

from django_otp import devices_for_user

from .models import Profile


def get_profile(user) -> Profile:
    profile = getattr(user, "_profile_cache", None)
    if profile is None:
        profile, _ = Profile.objects.get_or_create(user=user)
        user._profile_cache = profile
    return profile


def timezone_choices() -> list[str]:
    names = sorted(available_timezones())
    return names or ["UTC"]


def zone_or_none(name: str):
    try:
        return ZoneInfo(name)
    except Exception:
        return None


def confirmed_totp_devices(user):
    return [d for d in devices_for_user(user, confirmed=True) if d.__class__.__name__ == "TOTPDevice"]


def has_two_factor(user) -> bool:
    return bool(user.is_authenticated and confirmed_totp_devices(user))


def pending_totp_device(user):
    from django_otp.plugins.otp_totp.models import TOTPDevice
    return TOTPDevice.objects.filter(user=user, confirmed=False).order_by("-id").first()
