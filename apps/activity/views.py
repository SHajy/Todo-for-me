from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.errors import ConflictError, CoreError, ObjectNotFoundError

from . import services


@login_required
@require_POST
def undo_view(request, event_id):
    try:
        services.undo(request.user, event_id)
    except ObjectNotFoundError:
        return JsonResponse({"ok": False, "message": _("İşlem bulunamadı")}, status=404)
    except ConflictError as exc:
        return JsonResponse({"ok": False, "message": str(exc), "reload": True}, status=409)
    except CoreError as exc:
        return JsonResponse({"ok": False, "message": str(exc)}, status=400)
    return JsonResponse({"ok": True, "message": _("Geri alındı")})
