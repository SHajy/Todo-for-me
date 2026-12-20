from . import services


def cleanup() -> int:
    return services.discard_stale()
