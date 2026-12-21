from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.core.errors import CoreError
from apps.ui.shell import page

from . import feed as feed_builder
from . import selectors, services

NEW_URL = "capture_new_feed_url"


@login_required
def index(request):
    new_url = request.session.pop(NEW_URL, None)
    state = selectors.mail_state()
    return page(request, "capture/index.html", "capture", title=_("Yakalama"),
                feeds=selectors.list_feeds(request.user), new_url=new_url, mail_enabled=settings.MAIL_INGEST_ENABLED,  # noqa: E501
                mail_state=state, mail_senders=len(settings.MAIL_ALLOWED_SENDERS),
                quick_add_url=request.build_absolute_uri(reverse("api:quick-add")))


@login_required
@require_POST
def feed_create(request):
    try:
        feed, token = services.create_feed(request.user, name=request.POST.get("name", ""),
                                           include_holidays=request.POST.get("include_holidays") == "on")
    except CoreError as exc:
        messages.error(request, str(exc))
        return redirect("capture:index")
    request.session[NEW_URL] = request.build_absolute_uri(reverse("ics_feed", args=[token]))
    return redirect("capture:index")


@login_required
@require_POST
def feed_revoke(request, feed_id):
    try:
        services.revoke_feed(request.user, feed_id)
    except CoreError:
        raise Http404 from None
    messages.success(request, _("Bağlantı iptal edildi"))
    return redirect("capture:index")


@login_required
@require_POST
def feed_delete(request, feed_id):
    try:
        services.delete_feed(request.user, feed_id)
    except CoreError:
        raise Http404 from None
    return redirect("capture:index")


@require_GET
def ics_feed(request, token):
    """Public, read-only; the unguessable token is the credential."""
    feed = selectors.feed_by_token(token)
    if feed is None:
        raise Http404
    services.touch_feed(feed)
    resp = HttpResponse(feed_builder.build(feed), content_type="text/calendar; charset=utf-8")
    resp["Cache-Control"] = "private, max-age=300"
    resp["Content-Disposition"] = 'inline; filename="todo.ics"'
    return resp
