import json
import re
from pathlib import Path

from django.conf import settings
from django.urls import reverse
from django.utils.html import escape

from apps.core import shortcuts

STATIC = Path(settings.BASE_DIR) / "static"


def test_required_static_files_exist():
    for rel in ["css/app.css", "js/app.js", "vendor/htmx.min.js", "vendor/alpine.min.js", "sw.js",
                "manifest.webmanifest", "icons/icon-192.png", "icons/icon-512.png",
                "icons/icon-maskable-512.png", "icons/icon.svg", "fonts/geist-sans-latin-400-normal.woff2"]:
        assert (STATIC / rel).exists(), rel


def test_css_has_no_cdn_and_js_no_external_urls():
    for rel in ["css/app.css", "js/app.js", "sw.js"]:
        text = (STATIC / rel).read_text(encoding="utf-8")
        pattern = r"url\(\s*[\"']?https?://" if rel.endswith(".css") else r"https?://(?!www\.w3\.org)"
        assert not re.search(pattern, text), rel


def test_manifest_valid():
    m = json.loads((STATIC / "manifest.webmanifest").read_text(encoding="utf-8"))
    sizes = {(i["sizes"], i.get("purpose")) for i in m["icons"]}
    assert ("192x192", "any") in sizes and ("512x512", "maskable") in sizes
    assert m["display"] == "standalone" and m["start_url"]


def test_pwa_routes(client):
    sw = client.get("/sw.js")
    assert sw.status_code == 200 and sw["Service-Worker-Allowed"] == "/"
    assert client.get("/manifest.webmanifest")["Content-Type"].startswith("application/manifest+json")
    off = client.get("/cevrimdisi/")
    assert off.status_code == 200 and "<script" in off.content.decode()


def test_sw_never_caches_post_or_api():
    sw = (STATIC / "sw.js").read_text(encoding="utf-8")
    assert "req.method !== 'GET'" in sw and "/api/" in sw and "HX-Request" in sw


def test_shortcuts_single_source(auth):
    html = auth.get(reverse("ui:today")).content.decode()
    block = re.search(r'<script id="app-data" type="application/json">(.*?)</script>', html, re.S)
    data = json.loads(block.group(1))
    assert [s["id"] for s in data["shortcuts"]] == [s["id"] for s in shortcuts.SHORTCUTS]
    needed = {"q", "?", "j", "k", "x", "e", "Enter", "Delete", "s", "Escape"}
    keys = {k for s in shortcuts.SHORTCUTS for k in s["keys"]}
    assert needed <= keys and {"g"} <= keys
    for label in shortcuts.SHORTCUTS:
        assert escape(str(label["label"])) in html  # help dialog is generated from the same list


def test_js_matches_sources():
    built = (STATIC / "js" / "app.js").read_text(encoding="utf-8")
    for src in sorted((STATIC / "src" / "js").glob("*.js")):
        assert src.read_text(encoding="utf-8") in built, f"{src.name} not built: run scripts/build_js.py"
