"""Shared API plumbing: CoreError -> HTTP mapping."""
from rest_framework import status
from rest_framework.response import Response

from apps.core.errors import (
    ConflictError,
    CoreError,
    ImproperlyScopedError,
    ObjectNotFoundError,
    ValidationFailedError,
)


def core_error_response(exc: CoreError) -> Response | None:
    if isinstance(exc, ObjectNotFoundError):
        return Response({"detail": str(exc) or "Not found"}, status=status.HTTP_404_NOT_FOUND)
    if isinstance(exc, ConflictError):
        return Response({"detail": str(exc), "code": "conflict"}, status=status.HTTP_409_CONFLICT)
    if isinstance(exc, ValidationFailedError):
        body = {"detail": str(exc)}
        if hasattr(exc, "pos"):
            body["pos"] = exc.pos
        return Response(body, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(exc, ImproperlyScopedError):
        return None
    return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class CoreErrorMixin:
    """Add to any APIView/ViewSet: translates domain errors to 404/400/409."""

    def handle_exception(self, exc):
        if isinstance(exc, CoreError):
            resp = core_error_response(exc)
            if resp is not None:
                self.raise_uncaught_exception = False
                return resp
        return super().handle_exception(exc)


__all__ = ["CoreErrorMixin", "core_error_response"]
