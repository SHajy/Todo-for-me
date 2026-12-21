from .errors import ImproperlyScopedError


def scoped(qs, user):
    """Every query on user data MUST go through this."""
    if "user" not in {f.name for f in qs.model._meta.get_fields()}:
        raise ImproperlyScopedError(f"{qs.model.__name__} has no user field")
    return qs.filter(user=user)
