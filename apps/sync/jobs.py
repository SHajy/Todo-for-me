from . import services


def sync_all():
    """django-q schedule target: every 5 min; unreachable peers are skipped (last_error recorded)."""
    return [{k: r[k] for k in ("peer", "ok", "pulled", "pushed", "error")} for r in services.sync_all()]
