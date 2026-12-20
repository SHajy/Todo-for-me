"""Text extraction. Text PDFs: pypdf (no OCR). Scanned pages / images: tesseract CLI (tur+rus+eng).

Handwriting is not recognised. OCR degrades gracefully: a missing tesseract is a clear message, never a crash.
"""
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

import pillow_heif
from django.conf import settings
from django.utils.translation import gettext as _
from PIL import Image, ImageOps
from pypdf import PdfReader

pillow_heif.register_heif_opener()
MAX_PAGES = 10
MIN_TEXT = 25            # fewer characters than this on a PDF page = treat as scanned
MAX_PIXELS = 50_000_000
OCR_TIMEOUT = 90


class OcrUnavailable(Exception):
    """Tesseract missing or language data absent; message is user-facing."""


def tesseract_path() -> str | None:
    return shutil.which(settings.TESSERACT_CMD)


def _prepare(img: Image.Image) -> Image.Image:
    img = ImageOps.exif_transpose(img).convert("RGB")
    longest = max(img.size)
    if longest > 3200:
        scale = 3200 / longest
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    return img


def ocr_image(img: Image.Image) -> str:
    exe = tesseract_path()
    if exe is None:
        raise OcrUnavailable(_("Tesseract kurulu değil; metin okunamadı. Alanları elle doldurabilirsiniz."))
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "page.png"
        _prepare(img).save(src, "PNG")
        try:
            run = subprocess.run([exe, str(src), "stdout", "-l", settings.OCR_LANGS],
                                 capture_output=True, timeout=OCR_TIMEOUT, check=False)
        except subprocess.TimeoutExpired:
            raise OcrUnavailable(_("Metin okuma zaman aşımına uğradı.")) from None
    if run.returncode != 0:
        raise OcrUnavailable(_("Tesseract çalışmadı (dil verisi tur/rus/eng kurulu mu?). Alanları elle doldurabilirsiniz."))  # noqa: E501
    return run.stdout.decode("utf-8", "replace").strip()


def open_image(path: Path) -> Image.Image:
    img = Image.open(path)
    if img.width * img.height > MAX_PIXELS:
        raise ValueError("image too large")
    img.load()
    return img


def pdf_page_count(path: Path) -> int:
    return len(PdfReader(str(path)).pages)


def render_pdf_page(path: Path, index: int = 0, scale: float = 2.0) -> Image.Image:
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(path))
    try:
        return pdf[index].render(scale=scale).to_pil()
    finally:
        pdf.close()


def extract_pdf(path: Path) -> tuple[str, str, str]:
    """Returns (text, source, warning); source is text | ocr | mixed | none."""
    reader = PdfReader(str(path))
    texts, used_text, used_ocr, warning = [], False, False, ""
    for i, page in enumerate(reader.pages[:MAX_PAGES]):
        t = (page.extract_text() or "").strip()
        if len(t) >= MIN_TEXT:
            texts.append(t)
            used_text = True
            continue
        try:
            texts.append(ocr_image(render_pdf_page(path, i)))
            used_ocr = True
        except OcrUnavailable as exc:
            warning = str(exc)
    source = "mixed" if used_text and used_ocr else "text" if used_text else "ocr" if used_ocr else "none"
    return "\n\n".join(x for x in texts if x), source, warning


def extract_image(path: Path) -> tuple[str, str, str]:
    try:
        return ocr_image(open_image(path)), "ocr", ""
    except OcrUnavailable as exc:
        return "", "none", str(exc)


def thumbnail_jpeg(path: Path, kind: str, size: int = 1200) -> bytes:
    """Re-encoded preview, so the browser never receives the uploaded bytes."""
    img = render_pdf_page(path, 0, 1.5) if kind == "pdf" else open_image(path)
    img = _prepare(img)
    img.thumbnail((size, size))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return buf.getvalue()
