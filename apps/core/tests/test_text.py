from apps.core.text import fold


def test_fold_turkish_case_variants_agree():
    assert fold("ISIK") == fold("ışık") == fold("Işık") == fold("İşik") == "isik"
