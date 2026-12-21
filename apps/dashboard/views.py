import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.errors import CoreError, ObjectNotFoundError
from apps.ui.shell import page

from . import review, services


def _guard(fn):
    def wrapper(request, *a, **kw):
        try:
            return fn(request, *a, **kw)
        except ObjectNotFoundError:
            return JsonResponse({"ok": False, "message": _("Görünüm bulunamadı")}, status=404)
        except CoreError as exc:
            return JsonResponse({"ok": False, "message": str(exc)}, status=400)
    wrapper.__name__ = fn.__name__
    return wrapper


@login_required
@require_POST
@_guard
def save(request):
    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"ok": False, "message": _("Geçersiz istek")}, status=400)
    layout = services.save_layout(
        request.user, body.get("items"), layout_id=body.get("layout_id"), name=body.get("name"),
        make_default=bool(body.get("default")))
    return JsonResponse({"ok": True, "layout_id": layout.pk, "message": _("Görünüm kaydedildi")})


@login_required
@require_POST
@_guard
def make_default(request, layout_id):
    services.set_default(request.user, layout_id)
    return JsonResponse({"ok": True, "message": _("Varsayılan görünüm değişti")})


@login_required
@require_POST
@_guard
def remove(request, layout_id):
    services.delete_layout(request.user, layout_id)
    return JsonResponse({"ok": True, "message": _("Görünüm silindi")})


@login_required
def weekly_review(request):
    now = timezone.now()
    data = review.weekly_review(request.user, timezone.localdate(), now)
    groups = [(_("Gecikmiş"), data["overdue"]), (_("Tarihsiz"), data["undated"]),
              (_("14 gündür dokunulmamış"), data["stale"])]
    return page(request, "dashboard/review.html", "dashboard", title=_("Haftalık gözden geçirme"),
                groups=groups, plan=review.daily_plan(request.user, timezone.localdate()))
