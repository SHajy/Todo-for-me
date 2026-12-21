from apps.core.errors import ObjectNotFoundError
from apps.core.scoping import scoped

from .models import OcrDocument


def list_documents(user):
    return scoped(OcrDocument.objects.all(), user)


def get_document(user, doc_id) -> OcrDocument:
    try:
        return scoped(OcrDocument.objects.all(), user).get(pk=doc_id)
    except (OcrDocument.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Document not found") from None
