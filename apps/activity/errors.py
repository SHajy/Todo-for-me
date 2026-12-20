from apps.core.errors import CoreError


class ImmutableRecordError(CoreError):
    """Activity events are append-only (only ``undone_at`` may be set, via the undo service)."""
