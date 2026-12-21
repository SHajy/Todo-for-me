from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache

__all__ = ["service_worker", "offline", "web_manifest"]


@never_cache
def service_worker(request):
    path = settings.BASE_DIR / "static" / "sw.js"
    if not path.exists():
        raise Http404
    resp = FileResponse(open(path, "rb"), content_type="application/javascript")
    resp["Service-Worker-Allowed"] = "/"
    return resp


def web_manifest(request):
    path = settings.BASE_DIR / "static" / "manifest.webmanifest"
    if not path.exists():
        raise Http404
    return HttpResponse(path.read_bytes(), content_type="application/manifest+json")


def offline(request):
    return render(request, "ui/offline.html")
