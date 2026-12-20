"""Cross-check the Kotlin sync implementation against Django.

Regenerates the docs/SYNC.md section 8 vectors from apps/sync/auth.py and verifies that
  * docs/SYNC.md still lists them,
  * android/core/src/test/.../CryptoTest.kt asserts exactly those values,
  * the Kotlin schema (Schema.kt) matches the Django sync registry (tools/android_schema.py).
Run:  .venv/bin/python tools/crosscheck_sync_vectors.py       (exit 1 on any mismatch)
"""
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.test")
import django  # noqa: E402

django.setup()
from apps.sync import auth  # noqa: E402

OFFER = "11111111-1111-1111-1111-111111111111"
A, B = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
NA, NB = "nonceA-1234567890", "nonceB-1234567890"
vectors = {
    "sign GET": auth.sign("00" * 32, "GET", "/sync/v1/changes?since=0", "1700000000", b""),
    "sign POST": auth.sign("0f" * 32, "POST", "/sync/v1/apply", "1700000000", b'{"v":1,"records":[]}'),
    "request proof": auth.request_proof("s3cret", OFFER, B, NB),
    "response proof": auth.response_proof("s3cret", OFFER, A, NA, NB),
    "shared key": auth.derive_key("s3cret", OFFER, NA, NB),
}
docs = (ROOT / "docs/SYNC.md").read_text(encoding="utf-8")
kt = (ROOT / "android/core/src/test/kotlin/app/todo/core/CryptoTest.kt").read_text(encoding="utf-8")
bad = [f"{name}: {v}" for name, v in vectors.items() if v not in docs or v not in kt]
for name, v in vectors.items():
    print(f"{'OK ' if v in docs and v in kt else 'BAD'} {name:15} {v}")

schema = subprocess.run([sys.executable, str(ROOT / "tools/android_schema.py"), "--check",
                         str(ROOT / "android/core/src/main/kotlin/app/todo/core/Schema.kt")],
                        capture_output=True, text=True, env=os.environ)
print(schema.stdout.strip() or schema.stderr.strip())
if bad or schema.returncode:
    print("MISMATCH:", *bad, sep="\n  ")
    sys.exit(1)
