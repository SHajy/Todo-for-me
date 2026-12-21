"""Android string resources: key parity across values/ (tr source), values-en, values-ru, and every R.string used exists."""
import pathlib
import re
import sys

root = pathlib.Path(__file__).resolve().parent.parent / "android/app/src/main"
keys = {d: set(re.findall(r'<string name="([a-z0-9_]+)"', (root / "res" / d / "strings.xml").read_text(encoding="utf-8")))
        for d in ("values", "values-en", "values-ru")}
bad = False
for d, k in keys.items():
    for other, ok in keys.items():
        if k - ok:
            print(f"{d} has keys missing in {other}: {sorted(k - ok)}")
            bad = True
code = "\n".join(p.read_text(encoding="utf-8") for p in (root / "java").rglob("*.kt"))
code += (root / "AndroidManifest.xml").read_text() + "".join(p.read_text() for p in (root / "res/xml").glob("*.xml"))
used = set(re.findall(r"R\.string\.([a-z0-9_]+)", code)) | set(re.findall(r"@string/([a-z0-9_]+)", code))
if used - keys["values"]:
    print("used but undefined:", sorted(used - keys["values"]))
    bad = True
print("strings OK" if not bad else "strings FAILED")
sys.exit(1 if bad else 0)
