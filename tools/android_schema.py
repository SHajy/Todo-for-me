"""Print the sync schema DSL used by android/core/.../Schema.kt (derived from the Django registry).

    DJANGO_SETTINGS_MODULE=config.settings.test python tools/android_schema.py            # print
    ... python tools/android_schema.py --check android/core/src/main/kotlin/app/todo/core/SchemaDsl.kt
DSL line: ``label|soft|natural,fields|scalar:default,...|fk>target[!],...|m2m>target,...``
default: ``~`` null, ``s=text`` string, ``i=1`` int, ``f=0.0`` float, ``b=0|1`` bool, ``j=`` JSON null/[]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.test")
import django  # noqa: E402

django.setup()
from django.db import models  # noqa: E402
from django.db.models.fields import NOT_PROVIDED  # noqa: E402

from apps.sync import registry  # noqa: E402


def default_of(f):
    if f.null:
        return "~"
    d = f.default
    if d is NOT_PROVIDED:
        d = "" if isinstance(f, (models.CharField, models.TextField)) else None
    if callable(d):
        d = d()
    if isinstance(f, models.BooleanField):
        return f"b={int(bool(d))}"
    if isinstance(f, models.JSONField):
        return "j=" + ("[]" if d == [] else "null")
    if isinstance(f, models.FloatField):
        return f"f={float(d or 0)}"
    if isinstance(f, models.IntegerField):
        return f"i={int(d or 0)}"
    if d is None:
        return "~"
    return f"s={d}"


def dsl() -> list[str]:
    out = []
    for label, s in sorted(registry.specs().items()):
        sc = ",".join(f"{n}:{default_of(f)}" for n, f in s.scalars.items() if n != "created_at")
        fks = ",".join(f"{n}>{t}" + ("" if s.model._meta.get_field(n).null else "!") for n, t in s.fks.items())
        m2m = ",".join(f"{n}>{t}" for n, t in s.m2ms.items())
        out.append(f"{label}|{int(s.soft)}|{','.join(s.natural)}|{sc}|{fks}|{m2m}")
    return out


if __name__ == "__main__":
    lines = dsl()
    if len(sys.argv) > 2 and sys.argv[1] == "--check":
        text = open(sys.argv[2], encoding="utf-8").read()
        missing = [line for line in lines if line not in text]
        if missing:
            print("Kotlin schema is out of date for:\n" + "\n".join(missing))
            sys.exit(1)
        print("schema OK")
    else:
        print("\n".join(lines))
