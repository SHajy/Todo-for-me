import io
from datetime import date, timedelta
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from apps.core.errors import ConflictError, ValidationFailedError
from apps.ocr import engine, services, storage, suggest
from apps.ocr.models import OcrDocument
from apps.tasks.models import Task

pytestmark = pytest.mark.django_db
needs_tesseract = pytest.mark.skipif(engine.tesseract_path() is None, reason="tesseract not installed")


def text_pdf(text="ELEKTRIK FATURASI Son odeme tarihi 15.03.2030 Toplam 1.234,56 TL") -> bytes:
    stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref)
    return out


def text_image(text="FATURA 15.03.2030 Toplam 99,90 TL", fmt="PNG") -> bytes:
    img = Image.new("RGB", (1400, 300), "white")
    ImageDraw.Draw(img).text((30, 100), text, fill="black", font=ImageFont.load_default(size=56))
    buf = io.BytesIO()
    img.save(buf, fmt)
    return buf.getvalue()


def up(data, name="belge.pdf"):
    return SimpleUploadedFile(name, data)


@pytest.fixture(autouse=True)
def tmp_data(settings, tmp_path):
    settings.DATA_DIR = tmp_path


# ---- suggestions (pure) --------------------------------------------------------------
def test_suggest_turkish_invoice():
    s = suggest.suggest("ACME Elektrik A.Ş.\nFatura Tarihi: 01.03.2030\nSon Ödeme Tarihi: 15.03.2030\nGenel Toplam 1.234,56 TL")  # noqa: E501
    assert s == {"title": "ACME Elektrik A.Ş.", "date": "2030-03-15", "amount": "1234.56 TL"}


@pytest.mark.parametrize("text,date_,amount", [
    ("Due 2030-05-01\nTotal $1,299.00", "2030-05-01", "1299.00 USD"),
    ("Срок оплаты: 3 марта 2030\nИтого 5 000,50 руб", "2030-03-03", "5000.50 RUB"),
    ("Vade 7 Nisan 2030\nToplam 250,00 ₺", "2030-04-07", "250.00 TL"),
    ("no data here", "", ""),
    ("31.02.2030", "", ""),
])
def test_suggest_dates_amounts(text, date_, amount):
    s = suggest.suggest(text)
    assert (s["date"], s["amount"]) == (date_, amount)


# ---- upload & extraction -------------------------------------------------------------
def test_text_pdf_uses_text_layer_without_ocr(user):
    with mock.patch("apps.ocr.engine.ocr_image") as ocr:
        doc = services.upload(user, up(text_pdf()))
    ocr.assert_not_called()
    assert doc.source == "text" and doc.status == "processed"
    assert doc.suggestions["date"] == "2030-03-15" and doc.suggestions["amount"] == "1234.56 TL"


@needs_tesseract
def test_image_goes_through_tesseract(user):
    doc = services.upload(user, up(text_image(), "foto.png"))
    assert doc.source == "ocr" and "FATURA" in doc.text.upper()
    assert doc.suggestions["date"] == "2030-03-15"


@needs_tesseract
def test_scanned_pdf_renders_then_ocrs(user):
    buf = io.BytesIO()
    Image.open(io.BytesIO(text_image())).save(buf, "PDF")
    doc = services.upload(user, up(buf.getvalue()))
    assert doc.source == "ocr" and "FATURA" in doc.text.upper()


def test_heic_accepted(user):
    import pillow_heif
    heif = pillow_heif.from_pillow(Image.new("RGB", (64, 64), "white"))
    buf = io.BytesIO()
    heif.save(buf, format="HEIF")
    with mock.patch("apps.ocr.engine.tesseract_path", return_value=None):
        doc = services.upload(user, up(buf.getvalue(), "IMG_1.HEIC"))
    assert doc.kind == "image" and doc.stored_name.endswith(".heic")


def test_missing_tesseract_degrades_with_message(user):
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), "white").save(buf, "PNG")
    with mock.patch("apps.ocr.engine.tesseract_path", return_value=None):
        doc = services.upload(user, up(buf.getvalue(), "a.png"))
    assert doc.status == "processed" and doc.source == "none" and "Tesseract" in doc.note


def test_rejects_unknown_type_and_spoofed_extension(user):
    with pytest.raises(ValidationFailedError):
        services.upload(user, up(b"MZ\x90\x00 evil", "invoice.pdf"))
    with pytest.raises(ValidationFailedError):
        services.upload(user, up(b"<html><script>alert(1)</script>", "a.png"))
    assert OcrDocument.objects.count() == 0


def test_rejects_oversize(user, settings):
    settings.OCR_MAX_UPLOAD_BYTES = 100
    with pytest.raises(ValidationFailedError):
        services.upload(user, up(text_pdf()))


def test_corrupt_file_fails_softly_with_masked_note(user):
    doc = services.upload(user, up(b"%PDF-1.4 garbage", "x.pdf"))
    assert doc.status == "failed" and "garbage" not in doc.note


def test_stored_name_random_not_user_controlled(user):
    doc = services.upload(user, up(text_pdf(), "../../etc/passwd.pdf"))
    assert doc.original_name == "passwd.pdf"
    assert storage.SAFE.match(doc.stored_name) and storage.path_of(doc.stored_name).exists()
    with pytest.raises(ValueError):
        storage.path_of("../x.pdf")


# ---- save as task / double submit ----------------------------------------------------
def test_save_creates_task_once(user):
    doc = services.upload(user, up(text_pdf()))
    task = services.save_as_task(user, doc.pk, title="Elektrik öde", due_date="2030-03-15", amount="1234.56 TL")  # noqa: E501
    assert task.due_date == date(2030, 3, 15) and "1234.56 TL" in task.description
    doc.refresh_from_db()
    assert doc.status == "saved" and doc.task_id == task.pk
    with pytest.raises(ConflictError):
        services.save_as_task(user, doc.pk, title="again")
    assert Task.objects.count() == 1


def test_failed_save_releases_lock(user):
    doc = services.upload(user, up(text_pdf()))
    with pytest.raises(ValidationFailedError):
        services.save_as_task(user, doc.pk, title="x", due_date="not-a-date")
    doc.refresh_from_db()
    assert doc.status == "processed"
    assert services.save_as_task(user, doc.pk, title="ok")


def test_blank_title_rejected(user):
    doc = services.upload(user, up(text_pdf()))
    with pytest.raises(ValidationFailedError):
        services.save_as_task(user, doc.pk, title="  ")


# ---- cleanup -------------------------------------------------------------------------
def test_stale_unsaved_documents_removed_saved_kept(user):
    old = services.upload(user, up(text_pdf()))
    saved = services.upload(user, up(text_pdf()))
    services.save_as_task(user, saved.pk, title="x")
    fresh = services.upload(user, up(text_pdf()))
    OcrDocument.objects.filter(pk__in=[old.pk, saved.pk]).update(created_at=timezone.now() - timedelta(hours=25))  # noqa: E501
    path = storage.path_of(old.stored_name)
    assert services.discard_stale() == 1
    assert not path.exists()
    assert set(OcrDocument.objects.values_list("pk", flat=True)) == {saved.pk, fresh.pk}


def test_cleanup_schedule_exists():
    from django_q.models import Schedule
    assert Schedule.objects.get(name="ocr-cleanup").func == "apps.ocr.jobs.cleanup"


# ---- views ---------------------------------------------------------------------------
def test_pages_require_login(client):
    assert client.get(reverse("ocr:index"))["Location"].startswith("/giris/")


def test_flow_through_views(client, user):
    client.force_login(user)
    r = client.post(reverse("ocr:upload"), {"file": up(text_pdf())})
    doc = OcrDocument.objects.get()
    assert r["Location"] == reverse("ocr:detail", args=[doc.pk])
    html = client.get(reverse("ocr:detail", args=[doc.pk])).content.decode()
    assert "2030-03-15" in html and "El yazısı" in html and "data-once" in html
    r = client.post(reverse("ocr:save", args=[doc.pk]), {"title": "Elektrik", "due_date": "2030-03-15"})
    assert r.status_code == 302 and Task.objects.filter(title="Elektrik").exists()
    again = client.post(reverse("ocr:save", args=[doc.pk]), {"title": "Elektrik"})
    assert again.status_code == 302 and Task.objects.count() == 1


def test_download_is_attachment_octet_stream_nosniff(client, user):
    client.force_login(user)
    doc = services.upload(user, up(text_pdf(), "a<b>.pdf"))
    r = client.get(reverse("ocr:download", args=[doc.pk]))
    assert r["Content-Type"] == "application/octet-stream"
    assert r["Content-Disposition"].startswith("attachment") and r["X-Content-Type-Options"] == "nosniff"
    assert b"".join(r.streaming_content).startswith(b"%PDF")


def test_preview_is_reencoded_jpeg(client, user):
    client.force_login(user)
    doc = services.upload(user, up(text_pdf()))
    r = client.get(reverse("ocr:preview", args=[doc.pk]))
    assert r["Content-Type"] == "image/jpeg" and r.content[:3] == b"\xff\xd8\xff"


def test_other_users_document_is_404(client, user, other):
    doc = services.upload(user, up(text_pdf()))
    client.force_login(other)
    for name, method in [("detail", "get"), ("download", "get"), ("preview", "get"), ("save", "post"),
                         ("delete", "post")]:
        r = getattr(client, method)(reverse(f"ocr:{name}", args=[doc.pk]), {"title": "x"})
        assert r.status_code == 404, name
    assert OcrDocument.objects.filter(pk=doc.pk).exists()


def test_bad_upload_flashes_error(client, user):
    client.force_login(user)
    r = client.post(reverse("ocr:upload"), {"file": up(b"nope", "x.exe")})
    assert r.status_code == 302 and OcrDocument.objects.count() == 0
