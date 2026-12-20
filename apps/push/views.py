from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.errors import CoreError
from apps.ui.shell import page

from . import selectors, services, vapid


def _json_error(exc):
    from apps.core.errors import ObjectNotFoundError
    return JsonResponse({"ok": False, "error": str(exc)}, status=404 if isinstance(exc, ObjectNotFoundError) else 400)  # noqa: E501


@login_required
def devices(request):
    subs = [{"id": s.pk, "host": selectors.mask_endpoint(s.endpoint), "agent": s.user_agent,
             "active": s.active, "error": s.last_error, "at": s.last_success_at}
            for s in selectors.list_subscriptions(request.user)]
    return page(request, "push/devices.html", "push", title=_("Bildirimler"), subs=subs,
                configured=vapid.configured(), public_key=settings.VAPID_PUBLIC_KEY)


@login_required
@require_POST
def subscribe(request):
    try:
        services.subscribe(request.user, endpoint=request.POST.get("endpoint", ""),
                           p256dh=request.POST.get("p256dh", ""), auth=request.POST.get("auth", ""),
                           user_agent=request.META.get("HTTP_USER_AGENT", ""))
    except CoreError as exc:
        return _json_error(exc)
    return JsonResponse({"ok": True})


@login_required
@require_POST
def unsubscribe(request):
    try:
        services.unsubscribe(request.user, request.POST.get("endpoint", ""))
    except CoreError as exc:
        return _json_error(exc)
    return JsonResponse({"ok": True})


@login_required
@require_POST
def remove(request, sub_id):
    try:
        services.remove_subscription(request.user, sub_id)
    except CoreError:
        from django.http import Http404
        raise Http404 from None
    return redirect("push:devices")


@login_required
@require_POST
def test(request):
    from django.contrib import messages
    n = services.send_push(request.user, _("Test bildirimi"), _("Bildirimler çalışıyor."), "/bugun/")
    (messages.success if n else messages.error)(
        request, _("%(n)d cihaza gönderildi") % {"n": n} if n else _("Gönderilemedi (anahtar ya da abonelik yok)"))  # noqa: E501
    return redirect("push:devices")
