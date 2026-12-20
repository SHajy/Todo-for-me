from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.core.errors import CoreError
from apps.ui.shell import page

from . import dataexport, dataimport, services

SESSION_KEY = "ops_import"


def _download(data: bytes, content_type: str, filename: str) -> HttpResponse:
    resp = HttpResponse(data, content_type=content_type)
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = "private, no-store"
    return resp


@login_required
def data_page(request):
    return page(request, "ops/data.html", "data", title=_("Veri: dışa/içe aktar"))


@login_required
@require_GET
def export_csv(request):
    delim = ";" if request.GET.get("sep") == ";" else ","
    data = dataexport.to_csv(request.user, delimiter=delim, include_done=request.GET.get("done", "1") != "0")
    return _download(data, "text/csv; charset=utf-8", f"todo-{timezone.localdate():%Y%m%d}.csv")


@login_required
@require_GET
def export_json(request):
    return _download(dataexport.to_json(request.user), "application/json; charset=utf-8",
                     f"todo-{timezone.localdate():%Y%m%d}.json")


@login_required
@require_POST
def import_preview(request):
    upload = request.FILES.get("file")
    project = (request.POST.get("project") or "").strip()[:120]
    try:
        if upload is None:
            raise dataimport.ValidationFailedError(_("Dosya seçilmedi"))
        if upload.size > dataimport.MAX_BYTES:
            raise dataimport.ValidationFailedError(_("Dosya 2 MB sınırını aşıyor"))
        text = dataimport.decode(upload.read(dataimport.MAX_BYTES + 1))
        fmt, rows, warnings = dataimport.parse_rows(text)
    except CoreError as exc:
        messages.error(request, str(exc))
        return redirect("ops:data")
    request.session[SESSION_KEY] = {"text": text, "project": project, "fmt": fmt}
    return page(request, "ops/preview.html", "data", title=_("İçe aktarma önizlemesi"),
                info=dataimport.summary(fmt, rows, warnings, project))


@login_required
@require_POST
def import_confirm(request):
    staged = request.session.pop(SESSION_KEY, None)    # popped first: a double submit finds nothing
    if not staged:
        messages.error(request, _("İçe aktarılacak önizleme yok ya da zaten uygulandı"))
        return redirect("ops:data")
    try:
        fmt, rows, _w = dataimport.parse_rows(staged["text"], staged["fmt"])
        ids = services.import_rows(request.user, rows, fmt=fmt, project_name=staged["project"])
    except CoreError as exc:
        messages.error(request, str(exc))
        return redirect("ops:data")
    messages.success(request, _("%(n)d görev içe aktarıldı") % {"n": len(ids)})
    return redirect("ui:inbox")
