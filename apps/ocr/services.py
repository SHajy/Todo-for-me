import logging
import os
from datetime import date, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.errors import ConflictError, ValidationFailedError
from apps.tasks import services as task_services

from . import engine, selectors, storage, suggest
from .models import OcrDocument

log = logging.getLogger(__name__)
STALE_AFTER = timedelta(hours=24)


def upload(user, uploaded) -> OcrDocument:
    if uploaded is None:
        raise ValidationFailedError(_("Dosya seçilmedi"))
    if uploaded.size > settings.OCR_MAX_UPLOAD_BYTES:
        raise ValidationFailedError(_("Dosya çok büyük (en fazla %(mb)d MB)") % {
            "mb": settings.OCR_MAX_UPLOAD_BYTES // (1024 * 1024)})
    data = uploaded.read(settings.OCR_MAX_UPLOAD_BYTES + 1)
    sniffed = storage.sniff(data[:16])
    if sniffed is None:
        raise ValidationFailedError(_("Desteklenmeyen dosya türü (PDF, JPG, PNG, WEBP, HEIC)"))
    kind, ext = sniffed
    name = os.path.basename((uploaded.name or "belge").replace("\\", "/"))[:200] or "belge"
    stored = storage.write(data, ext)
    doc = OcrDocument.objects.create(user=user, original_name=name, stored_name=stored, kind=kind,
                                     size=len(data))
    process(doc)
    return doc


def process(doc: OcrDocument) -> OcrDocument:
    path = storage.path_of(doc.stored_name)
    try:
        if doc.kind == "pdf":
            text, source, warning = engine.extract_pdf(path)
        else:
            text, source, warning = engine.extract_image(path)
        doc.status, doc.text, doc.source, doc.note = "processed", text[:100000], source, warning[:200]
        doc.suggestions = suggest.suggest(text)
    except Exception as exc:  # corrupt / encrypted file: mask details
        log.warning("ocr failed for document %s: %s", doc.pk, type(exc).__name__)
        doc.status, doc.note = "failed", _("Dosya okunamadı; alanları elle doldurabilirsiniz.")
    doc.save()
    return doc


def _parse_date(value) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        raise ValidationFailedError(_("Tarih geçersiz")) from None


def save_as_task(user, doc_id, *, title, due_date=None, amount="", note=""):
    """Create the task once. A conditional UPDATE is the lock: a double click loses with 409."""
    doc = selectors.get_document(user, doc_id)
    title = (title or "").strip()
    if not title or len(title) > 500:
        raise ValidationFailedError(_("Başlık 1-500 karakter olmalı"))
    due = _parse_date(due_date)
    amount = (amount or "").strip()[:40]
    if not OcrDocument.objects.filter(pk=doc.pk, user=user).exclude(status__in=["saving", "saved"]).update(
            status="saving"):
        raise ConflictError(_("Bu belge zaten göreve çevrildi"))
    try:
        with transaction.atomic():
            lines = [(note or "").strip()[:2000]]
            if amount:
                lines.append(_("Tutar: %(a)s") % {"a": amount})
            lines.append(_("Belge: %(n)s") % {"n": doc.original_name})
            task = task_services.create_task(user, title=title, due_date=due,
                                             description="\n\n".join(x for x in lines if x))
            OcrDocument.objects.filter(pk=doc.pk).update(status="saved", task=task)
    except Exception:
        OcrDocument.objects.filter(pk=doc.pk, status="saving").update(status="processed")
        raise
    return task


def delete_document(user, doc_id) -> None:
    doc = selectors.get_document(user, doc_id)
    storage.remove(doc.stored_name)
    doc.delete()


def discard_stale(now=None) -> int:
    """Unsaved documents older than 24h (file + row)."""
    cutoff = (now or timezone.now()) - STALE_AFTER
    stale = list(OcrDocument.objects.filter(created_at__lt=cutoff, task__isnull=True).exclude(status="saved"))
    for doc in stale:
        storage.remove(doc.stored_name)
        doc.delete()
    return len(stale)
