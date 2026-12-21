"""Create/rename/delete projects, labels and saved filters from the sidebar."""
import re

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.errors import CoreError
from apps.filters import services as filter_services
from apps.labels import services as label_services
from apps.projects import services as project_services

__all__ = ["project_create", "project_view", "project_delete", "label_create", "filter_create",
           "filter_delete"]
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def _color(request, default):
    c = request.POST.get("color", "")
    return c if _COLOR.match(c) else default


def _guard(request, fn, ok_msg):
    try:
        obj = fn()
    except CoreError as exc:
        messages.error(request, str(exc) or _("Geçersiz istek"))
        return None
    messages.success(request, ok_msg)
    return obj


@login_required
@require_POST
def project_create(request):
    name = request.POST.get("name", "").strip()
    proj = _guard(request, lambda: project_services.create_project(
        request.user, name=name, color=_color(request, "#6366f1")), _("Proje oluşturuldu")) if name else None
    if proj:
        return redirect("ui:project", project_id=proj.id)
    return redirect(request.META.get("HTTP_REFERER", "/"))


@login_required
@require_POST
def project_view(request, project_id):
    mode = "board" if request.POST.get("view") == "board" else "list"
    _guard(request, lambda: project_services.update_project(request.user, project_id, view=mode),
           _("Görünüm kaydedildi"))
    return redirect(f"/projeler/{project_id}/?gorunum={mode}")


@login_required
@require_POST
def project_delete(request, project_id):
    _guard(request, lambda: project_services.delete_project(request.user, project_id), _("Proje silindi"))
    return redirect("ui:inbox")


@login_required
@require_POST
def label_create(request):
    name = request.POST.get("name", "").strip().lstrip("@")
    if name:
        _guard(request, lambda: label_services.create_label(
            request.user, name=name, color=_color(request, "#14b8a6")), _("Etiket oluşturuldu"))
    return redirect(request.META.get("HTTP_REFERER", "/"))


@login_required
@require_POST
def filter_create(request):
    name, query = request.POST.get("name", "").strip(), request.POST.get("query", "").strip()
    if name and query:
        _guard(request, lambda: filter_services.create_filter(
            request.user, name=name, query=query, color=_color(request, "#f59e0b")), _("Filtre kaydedildi"))
    return redirect("ui:filters")


@login_required
@require_POST
def filter_delete(request, filter_id):
    _guard(request, lambda: filter_services.delete_filter(request.user, filter_id), _("Filtre silindi"))
    return redirect("ui:filters")
