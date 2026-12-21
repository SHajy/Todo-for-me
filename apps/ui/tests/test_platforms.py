import re
from pathlib import Path

from django.conf import settings

ROOT = Path(settings.BASE_DIR)
RES = ROOT / "android" / "app" / "src" / "main" / "res"


def _keys(folder):
    return dict(re.findall(r'<string name="(\w+)"[^>]*>(.*?)</string>',
                           (RES / folder / "strings.xml").read_text(encoding="utf-8")))


def test_android_strings_complete_in_tr_en_ru():
    base = _keys("values")
    for folder in ("values-en", "values-ru"):
        other = _keys(folder)
        assert set(other) == set(base), folder
        assert all(v.strip() for v in other.values())
    ru = _keys("values-ru")
    cyrillic = [k for k, v in ru.items() if re.search("[а-яА-Я]", v)]
    assert len(cyrillic) >= len(ru) - 3  # only brand names / URLs may stay Latin


def test_android_manifest_share_and_widget():
    m = (ROOT / "android/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    assert "android.intent.action.SEND" in m and "text/plain" in m and "appwidget.provider" in m
    assert (ROOT / ".github/workflows/android.yml").exists()


def test_windows_scripts_present_crlf_and_translated():
    for name in ["kur.bat", "baslat.bat", "durdur.bat", "guncelle.bat", "kisayol-olustur.ps1", "todo.vbs"]:
        assert (ROOT / "windows" / name).exists(), name
    for name in ["kur.bat", "baslat.bat", "durdur.bat", "guncelle.bat"]:
        assert b"\r\n" in (ROOT / "windows" / name).read_bytes()
    dil = (ROOT / "windows" / "_dil.bat").read_text(encoding="utf-8")
    blocks = re.split(r"^:m_", dil, flags=re.M)[1:]
    assert len(blocks) == 3
    keysets = [set(re.findall(r'set "(M_\w+)=', b)) for b in blocks]
    assert keysets[0] == keysets[1] == keysets[2] and len(keysets[0]) >= 10
    assert re.search("[а-я]", blocks[2])
    vbs = (ROOT / "windows" / "todo.vbs").read_bytes().decode("utf-16")
    assert "Case \"ru\"" in vbs and "app=" in vbs.replace("--app=", "app=")


def test_launcher_starts_worker_and_stops_on_close():
    vbs = (ROOT / "windows/todo.vbs").read_bytes().decode("utf-16")
    assert "_isci.bat" in vbs and "_durdur_sessiz.bat" in vbs and "--user-data-dir" in vbs
    for name in ["_isci.bat", "_durdur_sessiz.bat"]:
        assert b"\r\n" in (ROOT / "windows" / name).read_bytes()
    assert "qcluster" in (ROOT / "windows/_isci.bat").read_text(encoding="utf-8")
