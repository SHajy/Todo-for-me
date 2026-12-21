"""Live interop check: real Django server <-> Kotlin SyncRunner (JVM, no Android SDK needed).

Starts a throw-away Django (temp DB/data dir), seeds a task/label/note, pairs the Kotlin client with a
pairing code, syncs both ways (incl. a 300 KB blob upload) and verifies the rows server-side.
Needs the Kotlin compiler jars from Gradle's lib dir (see tools/kt_core_test.sh). Usage:
    .venv/bin/python tools/live_sync_check.py [GRADLE_LIB_DIR]
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIB = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                   pathlib.Path(shutil.which("gradle")).resolve().parent.parent / "lib")
tmp = pathlib.Path(tempfile.mkdtemp(prefix="live-sync-"))
env = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings.dev", "TODO_DATA_DIR": str(tmp / "data"),
       "DATABASE_URL": f"sqlite:///{tmp}/db.sqlite3", "ALLOWED_HOSTS": "*", "DJANGO_DEBUG": "true"}
PORT = "8791"
py = sys.executable


def run(*a, **kw):
    return subprocess.run(a, cwd=ROOT, env=env, check=True, capture_output=True, text=True, **kw).stdout


# 1) Kotlin classes
kc = ":".join(str(LIB / j) for j in ["kotlin-compiler-embeddable-2.0.21.jar", "kotlin-stdlib-2.0.21.jar",
              "kotlin-script-runtime-2.0.21.jar", "kotlin-reflect-2.0.21.jar", "kotlinx-coroutines-core-jvm-1.6.4.jar",
              "trove4j-1.0.20200330.jar", "annotations-24.0.1.jar", "kotlin-daemon-embeddable-2.0.21.jar"])
std = str(LIB / "kotlin-stdlib-2.0.21.jar")
out = tmp / "kt"
for src, cp in (("src/main/kotlin", std), ("src/test/kotlin", f"{std}:{out}:{LIB}/junit-4.13.2.jar:{LIB}/hamcrest-core-1.3.jar")):
    subprocess.run(["java", "-cp", kc, "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-no-stdlib", "-no-reflect",
                    "-cp", cp, "-d", str(out), str(ROOT / "android/core" / src)], check=True, capture_output=True)

# 2) Django: migrate, seed, offer
seed = f"""
import django; django.setup()
from django.contrib.auth import get_user_model
from apps.sync import auth
from apps.tasks import services as ts
from apps.labels import services as ls
U = get_user_model(); u = U.objects.create_user('live', password='x' * 12)
l = ls.create_label(u, name='server-label'); ts.create_task(u, title='from django', label_ids=[l.pk])
print(auth.encode_code(auth.create_offer(u), 'http://127.0.0.1:{PORT}'))
"""
run(py, "manage.py", "migrate", "-v", "0")
code = run(py, "-c", seed).strip().splitlines()[-1]
srv = subprocess.Popen([py, "manage.py", "runserver", f"127.0.0.1:{PORT}", "--noreload"], cwd=ROOT, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/sync/v1/hello", timeout=1)
            break
        except Exception:
            time.sleep(0.5)
    res = subprocess.run(["java", "-cp", f"{std}:{out}", "app.todo.core.LiveSyncKt", code, str(tmp / "blobs")],
                         capture_output=True, text=True)
    line = [ln for ln in res.stdout.splitlines() if ln.startswith("{")]
    assert line, res.stdout + res.stderr
    r = json.loads(line[-1])
    print("kotlin:", r)
    check = f"""
import django; django.setup()
from apps.tasks.models import Task, ChecklistItem
from apps.labels.models import Label
from apps.sync.models import SyncBlob
from apps.sync import blobs
t = Task.objects.get(uuid='{r['task_uuid']}')
assert t.title == 'from kotlin' and str(t.due_date) == '2026-04-01', t
assert t.recurrence == {{'freq': 'monthly', 'interval': 1}}, t.recurrence
assert [l.name for l in t.labels.all()] == ['kotlin-label']
assert t.checklist.count() == 1
b = SyncBlob.objects.get(sha256='{r['sha']}')
assert blobs.has_bytes('{r['sha']}'), 'blob bytes not uploaded'
print('django-side checks passed')
"""
    print(run(py, "-c", check).strip())
    assert r["pull_ok"] and r["push_ok"] and "from django" in r["pulled_titles"] and r["pending"] == 0, r
    assert r["blobs_up"] == 1, r
    print("LIVE INTEROP OK")
finally:
    srv.terminate()
    shutil.rmtree(tmp, ignore_errors=True)
