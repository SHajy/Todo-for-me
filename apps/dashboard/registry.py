"""Widget registry: ``@register(key, title, template=...)`` on a ``fn(user, today) -> dict``."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from apps.core.flags import is_enabled

SIZES = ("s", "m", "l")


@dataclass(frozen=True)
class Widget:
    key: str
    title: object  # str or lazy str
    data: Callable
    template: str
    sizes: tuple = SIZES
    default_size: str = "m"
    flag: str | None = None

    @property
    def enabled(self) -> bool:
        return self.flag is None or is_enabled(self.flag)


_REGISTRY: dict[str, Widget] = {}


def register(key: str, title, *, template: str | None = None, sizes=SIZES, default_size="m",
             flag: str | None = None):
    def deco(fn):
        _REGISTRY[key] = Widget(key, title, fn, template or f"dashboard/widgets/{key}.html",
                                tuple(sizes), default_size, flag)
        return fn
    return deco


def all_widgets() -> list[Widget]:
    return [w for w in _REGISTRY.values() if w.enabled]


def get(key: str) -> Widget | None:
    w = _REGISTRY.get(key)
    return w if w and w.enabled else None
