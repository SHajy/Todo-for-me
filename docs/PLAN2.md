# Tur 2 — Eksik modüller (belge §7.3, 7.7–7.11, 9, 11)
Yeni uygulamalar iskelet olarak kayıtlı (settings + urls). Sahiplik:
- Ajan C: apps/{activity,reminders,calendars,notes,dashboard}, apps/tasks/hooks.py (+ tasks/services içinde yalnızca kanca çağrıları), ui'daki /pano/ görünümü.
- Ajan D: apps/{capture,push,ocr,accounts,ops}, config/settings/*, config/urls.py, ui giriş görünümünün TOTP/axes uyumu.
Her ajan kendi şablonlarını templates/<app>/ altında, `ui/shell.html` düzenini genişleterek yazar; kenar çubuğu bağlantılarını lead ekler.
Yeni metinler i18n ({% trans %}); en/ru çevirisi lead tarafından scripts/i18n.py ile tamamlanır (ajanlar sync edebilir).
