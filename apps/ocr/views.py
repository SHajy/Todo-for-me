from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.core.errors import ConflictError, CoreError, ObjectNotFoundError
from apps.ui.shell import page

from . import engine, selectors, services, storage


def _doc_or_404(user, doc_id):
    try:
        return selectors.get_document(user, doc_id)
    except ObjectNotFoundError:
        raise Http404 from None


@login_required
def index(request):
    return page(request, "ocr/index.html", "ocr", title=_("Belge tarama"),
                docs=selectors.list_documents(request.user)[:30], ocr_ready=engine.tesseract_path() is not None)  # noqa: E501


@login_required
@require_POST
def upload(request):
    try:
        doc = services.upload(request.user, request.FILES.get("file"))
    except CoreError as exc:
        messages.error(request, str(exc))
        return redirect("ocr:index")
    return redirect("ocr:detail", doc_id=doc.pk)


@login_required
def detail(request, doc_id):
    doc = _doc_or_404(request.user, doc_id)
    return page(request, "ocr/detail.html", "ocr", title=_("Belge"), doc=doc, s=doc.suggestions or {},
                ocr_ready=engine.tesseract_path() is not None)


@login_required
@require_POST
def save(request, doc_id):
    _doc_or_404(request.user, doc_id)
    try:
        task = services.save_as_task(request.user, doc_id, title=request.POST.get("title", ""),
                                     due_date=request.POST.get("due_date", ""), amount=request.POST.get("amount", ""),  # noqa: E501
                                     note=request.POST.get("note", ""))
    except ConflictError as exc:
        messages.error(request, str(exc))
        return redirect("ocr:index")
    except CoreError as exc:
        messages.error(request, str(exc))
        return redirect("ocr:detail", doc_id=doc_id)
    messages.success(request, _("Görev oluşturuldu"))
    return redirect("ui:task_page", task_id=task.pk)


@login_required
@require_POST
def delete(request, doc_id):
    _doc_or_404(request.user, doc_id)
    services.delete_document(request.user, doc_id)
    return redirect("ocr:index")


@login_required
@require_GET
def preview(request, doc_id):
    doc = _doc_or_404(request.user, doc_id)
    try:
        data = engine.thumbnail_jpeg(storage.path_of(doc.stored_name), doc.kind)
    except Exception:
        raise Http404 from None
    resp = HttpResponse(data, content_type="image/jpeg")
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = "private, no-store"
    return resp


@login_required
@require_GET
def download(request, doc_id):
    doc = _doc_or_404(request.user, doc_id)
    try:
        fh = open(storage.path_of(doc.stored_name), "rb")
    except (OSError, ValueError):
        raise Http404 from None
    resp = FileResponse(fh, as_attachment=True, filename=doc.original_name, content_type="application/octet-stream")  # noqa: E501
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = "private, no-store"
    return resp
