# İşletim notları (Ajan D modülleri)

## Ortam değişkenleri
| Değişken | Amaç |
|---|---|
| `DJANGO_SECRET_KEY` (≥50 karakter), `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `BEHIND_PROXY=1` | prod (`config.settings.prod`; `check --deploy` temiz) |
| `TODO_DATA_DIR` | belge/yedek/VAPID dosyaları (varsayılan `./data`) |
| `TODO_BACKUP_KEY` veya `TODO_BACKUP_KEY_FILE`, `TODO_BACKUP_DIR`, `TODO_BACKUP_KEEP` | şifreli yedek (`python manage.py yedek_anahtar_uret`) |
| `VAPID_PRIVATE_KEY` (PEM yolu), `VAPID_PUBLIC_KEY`, `VAPID_CONTACT` | web push (`python manage.py vapid_anahtar_uret`) |
| `MAIL_INGEST_ENABLED=1`, `MAIL_IMAP_HOST/PORT/USER/PASSWORD/FOLDER`, `MAIL_ALLOWED_SENDERS`, `MAIL_OWNER_USERNAME` | e-postadan görev (varsayılan kapalı) |
| `OCR_MAX_UPLOAD_BYTES`, `TESSERACT_CMD` | OCR |
| `AXES_FAILURE_LIMIT`, `AXES_COOLOFF_HOURS` | giriş kısıtlama (5 hata → 1 saat 429) |

## Komutlar
`yedek_anahtar_uret`, `yedek_al`, `yedek_geri_yukle <dosya> [--uygula]` (varsayılan deneme), `saglik`, `guncelle`, `vapid_anahtar_uret`,
`qcluster` (zamanlanmış işler: e-posta 5 dk, günlük yedek 03:10, saklama 03:40, OCR temizliği saatlik).

## Paylaş → Todo
Oturum açıkken `POST /api/v1/quick-add/` (`text`, isteğe bağlı `client_id` UUID, CSRF belirteci). 201 yeni, 200 aynı `client_id` zaten var. Sesle ekleme hızlı ekle penceresindeki mikrofon düğmesidir (tarayıcı konuşma tanıma).

## Sayfalar
`/accounts/` ayarlar · `/capture/` ICS + e-posta + paylaş · `/push/` bildirim cihazları · `/ocr/` belge tarama · `/ops/data/` dışa/içe aktar · `/sistem/` (yalnızca `is_staff`) · `/ics/<token>.ics` salt okunur takvim.

## Toplantılar (`/meetings/`)
Notlar, gündem, dosya/resim ekleri, tarayıcıdan ses kaydı ve **yerel, internetsiz** yazıya çevirme (faster-whisper; bulut yok).
Dosyalar `TODO_DATA_DIR/meetings/` altında rastgele adlarla durur (git dışı); şifreli yedeğe dahildir (`apps/ops/backup.py` `FILE_DIRS`).
Ses kaydı için sayfa https veya `localhost` olmalıdır (MediaRecorder). Katılımcılar kayıttan önce bilgilendirilmelidir (sayfada onay kutusu var).

| Değişken | Amaç |
|---|---|
| `WHISPER_MODEL` | model boyutu/adı (varsayılan `small`) |
| `WHISPER_MODEL_PATH` | çevrimdışı yerel model klasörü (verilirse `WHISPER_MODEL` yerine bu kullanılır) |
| `WHISPER_DIR` | indirilen modellerin önbelleği (varsayılan `TODO_DATA_DIR/whisper`) |
| `WHISPER_DEVICE`, `WHISPER_COMPUTE_TYPE` | `cpu` / `int8` (varsayılan) |
| `MEETINGS_MAX_FILE_BYTES`, `MEETINGS_MAX_AUDIO_BYTES` | ek sınırı (25 MB) / ses sınırı (300 MB) |

Model bir kez internetli bir makinede indirilir: `python manage.py whisper_indir [--model small]`.
Çalışma anında ağ kullanılmaz (`local_files_only`). Model yoksa kayıt durumu **Model yok** olur ve sayfada
«Model indirilemedi / çevrimdışı model yolu: WHISPER_MODEL_PATH» görünür; modeli kurup «Yeniden dene» yeterlidir.
Yazıya çevirme `qcluster` içinde çalışır (görev başına 6 saat zaman aşımı; `Q_CLUSTER["retry"]` küçük olsa da
çift çalışmayı durum kilidi engeller). Yarım kalan yükleme parçaları `meetings_tmp/` içinde 24 saat sonra temizlenir
(`apps.meetings.jobs.cleanup`; zamanlama tanımı gerekirse sistem sayfasından/Schedule ile eklenir).
Android paylaşımı: `POST /api/v1/meetings/<id>/attachments/` (multipart `file`, isteğe bağlı `client_id`, `transcribe=0`).
