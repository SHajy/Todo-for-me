# Todo-for-me

Kişisel görev, not ve toplantı uygulaması. Windows ve Android'de kendi verisini tutar; aynı ağda cihazlar birbiriyle senkron olur.
Django + HTMX + Tailwind (Windows/web), yerel Kotlin + Compose (Android).

## Windows'ta kurulum
1. Python 3.12+ kurulu olsun.
2. Bu depoyu **Code → Download ZIP** ile indirip bir klasöre çıkar. Gerekli Python paketleri zip'in içinde (`windows\wheels`, Python 3.14 için); kurulum internetsiz çalışır. Başka bir Python sürümünde eksikleri internetten indirir.
3. `windows\kur.bat` çalıştır (sanal ortam, bağımlılıklar, veritabanı, kullanıcı oluşturma).
4. `windows\baslat.bat` ile başlat (telefondan erişim için `baslat.bat lan`). Adres: http://127.0.0.1:8765
5. İstersen `windows\kisayol-olustur.bat` ile masaüstü kısayolu oluştur.

## Android
`android/` klasörünü Android Studio'da aç, ya da GitHub Actions'ta "android" iş akışından debug APK indir.
Ayrıntı: `docs/ANDROID.md`. **Not:** Android uygulaması henüz gerçek cihazda derlenip denenmedi.

## Cihazları eşleştirme
Windows'ta **/sync/** sayfasından eşleştirme kodu üret, telefonda Senkron ekranına gir. Protokol: `docs/SYNC.md`.

## Geliştirme
```
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python manage.py migrate && python manage.py createowner
python manage.py runserver 127.0.0.1:8765
pytest -q
```
Diğer belgeler: `docs/PLAN.md`, `docs/PLAN2.md`, `docs/OPERASYON.md` (yedek, push, OCR, Whisper ayarları).
Ses yazıya çevirme için bir kez: `python manage.py whisper_indir`.

## Windows'ta tek tıkla açılış
Masaüstü kısayoluna (ya da `windows\todo.vbs`) tıklayınca sunucu ve arka plan işçisi (hatırlatmalar, otomatik senkron, yedek) gizli başlar, uygulama kendi penceresinde açılır. **Pencereyi kapatınca ikisi de kapanır.**
Kapansın istemiyorsan (örneğin telefondan senkron için PC'nin açık kalması gerekiyorsa) `TODO_KEEP=1` ortam değişkenini ayarla. Elle durdurmak için `windows\durdur.bat`.
