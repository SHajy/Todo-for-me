import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.meetings import services


@pytest.fixture
def meeting(user):
    return services.create_meeting(user, title="Haftalık")


@pytest.fixture
def logged(client, user):
    client.force_login(user)
    return client


def png_bytes(size=(40, 30)):
    buf = io.BytesIO()
    Image.new("RGB", size, "red").save(buf, "PNG")
    return buf.getvalue()


def upload(name, data, ctype="application/octet-stream"):
    return SimpleUploadedFile(name, data, content_type=ctype)


WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 40
