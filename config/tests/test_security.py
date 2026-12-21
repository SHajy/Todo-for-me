import os
import subprocess
import sys
from pathlib import Path

from config import middleware

ROOT = Path(__file__).resolve().parents[2]
GOOD_KEY = "Zq7xW2pL9vB4nM6tR8yU1iO3aS5dF0gHjKlPqRsTuVwXyZ12345-abc"


def test_csp_strict_policy(client):
    csp = client.get("/giris/")["Content-Security-Policy"]
    for part in ("default-src 'self'", "object-src 'none'", "base-uri 'self'", "form-action 'self'",
                 "frame-ancestors 'none'", "style-src-attr 'unsafe-inline'"):
        assert part in csp
    script = next(p for p in csp.split("; ") if p.startswith("script-src"))
    assert "'unsafe-eval'" in script and "'unsafe-inline'" not in script and "http" not in script
    style = next(p for p in csp.split("; ") if p.startswith("style-src "))
    assert "'unsafe-inline'" not in style


def test_csp_on_every_response_type(client, db):
    assert "Content-Security-Policy" in client.get("/nope-404/")
    assert "Content-Security-Policy" in client.get("/sw.js")


def test_relaxed_policy_only_for_api_docs():
    assert middleware.policy_for("/api/docs/") == middleware.DOCS
    assert "'unsafe-inline'" in middleware.DOCS
    assert middleware.policy_for("/api/schema/") == middleware.STRICT
    assert middleware.policy_for("/bugun/") == middleware.STRICT


def test_api_docs_get_relaxed_csp(client):
    r = client.get("/api/docs/")
    assert r.status_code == 200 and "cdn.jsdelivr.net" in r["Content-Security-Policy"]


def test_templates_have_no_inline_handlers_or_scripts():
    import re
    bad = re.compile(r"<script(?![^>]*\bsrc=)(?![^>]*application/json)|\son(click|focus|submit|change|load)=",
                     re.I)
    for p in (ROOT / "templates").rglob("*.html"):
        assert not bad.search(p.read_text(encoding="utf-8")), p


def _check_deploy(**env):
    full = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings.prod", **env}
    return subprocess.run([sys.executable, "manage.py", "check", "--deploy"], cwd=ROOT, env=full,
                          capture_output=True, text=True)


def test_prod_settings_check_deploy_clean():
    r = _check_deploy(DJANGO_SECRET_KEY=GOOD_KEY, ALLOWED_HOSTS="todo.example.com")
    assert r.returncode == 0 and "no issues" in r.stdout + r.stderr, r.stdout + r.stderr


def test_prod_refuses_weak_secret_and_default_hosts():
    assert _check_deploy(DJANGO_SECRET_KEY="short", ALLOWED_HOSTS="x.com").returncode != 0
    assert _check_deploy(DJANGO_SECRET_KEY=GOOD_KEY, ALLOWED_HOSTS="").returncode != 0


def test_prod_flags():
    code = ("from django.conf import settings as s;"
            "print(all([s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, s.SESSION_COOKIE_HTTPONLY,"
            "s.SECURE_SSL_REDIRECT,"
            "s.SECURE_HSTS_SECONDS >= 31536000, s.SECURE_CONTENT_TYPE_NOSNIFF, s.X_FRAME_OPTIONS == 'DENY',"
            "s.SECURE_REFERRER_POLICY == 'same-origin', not s.DEBUG]))")
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings.prod", "DJANGO_SECRET_KEY": GOOD_KEY,
           "ALLOWED_HOSTS": "todo.example.com"}
    r = subprocess.run([sys.executable, "-c", "import django;django.setup();" + code], cwd=ROOT, env=env,
                       capture_output=True, text=True)
    assert r.stdout.strip() == "True", r.stderr
