# Android uygulaması (yerel, çevrimdışı öncelikli)

WebView sarmalayıcı kaldırıldı. Android uygulaması **kendi yerel veritabanını** (Room/SQLite) tutar, internetsiz tam çalışır ve
aynı ağdaki Windows (Django) ile `docs/SYNC.md` protokolüyle doğrudan eşitlenir. Merkezi sunucu yoktur.

## Yapı
| Modül | İçerik | Test |
|---|---|---|
| `android/core` (saf JVM, Android bağımlılığı yok) | hızlı-ekle ayrıştırıcı (TR+EN), tekrar motoru, filtre dili + değerlendirici, `fold`, birleştirme motoru (alan düzeyi LWW, mezar taşları, doğal anahtar takma adları, bekleyen kayıtlar), HMAC imza + eşleşme, eş döngüsü (pull→push→blob), liste seçicileri | `gradle :core:test` (JUnit4; Python testlerinin portu + `SYNC.md` §8 vektörleri) |
| `android/app` | Room deposu, servisler (tüm yazmalar `LocalOps` üzerinden: sayaç + alan saatleri), OkHttp taşıyıcı, WorkManager, Compose ekranları, bildirimler, Glance widget, paylaşım hedefi | CI'da `assembleDebug` |

Veri katmanı **şema güdümlüdür**: her senkron model tek `records` tablosunda tam alan görüntüsü, alan saatleri/kaynakları,
`version`, mezar taşı verisiyle durur (`app.todo.core.Schema` alanları tanımlar). Böylece sunucuya yeni model eklemek göç gerektirmez.
`Schema.kt` içindeki satırlar Django kayıt defterinden üretilir: `python tools/android_schema.py` (CI `tools/crosscheck_sync_vectors.py` ile doğrular).

## Derleme
Gereken: JDK 17, Android SDK 35, Gradle 8.10+ (depoda wrapper yok; `gradle wrapper --gradle-version 8.10.2` ile üretebilirsiniz).
```
cd android
gradle :core:test            # Android SDK gerekmez
gradle :app:assembleDebug    # app/build/outputs/apk/debug/*.apk
```
SDK'sız ortamda yalnızca Kotlin derleyicisiyle çekirdek testleri: `tools/kt_core_test.sh [GRADLE_LIB_DIR]`.
Gerçek Django ile uçtan uca uyum: `.venv/bin/python tools/live_sync_check.py` (geçici Django + Kotlin istemci; eşleşme, çek, it, blob yükleme).
CI: `.github/workflows/android.yml` → `:core:test`, sonra `assembleDebug`, APK artifact'ı; Windows zip işi korunur.

## Eşleştirme ve kullanım
1. Windows'ta sunucu **LAN'a açık** başlatılmalı (`ALLOWED_HOSTS` LAN IP'sini veya `*` içermeli, `0.0.0.0` dinleme). `python manage.py sync_listen` (UDP 47017) telefonun "Ağı tara" önerisi için.
2. PC: Senkron sayfası → eşleştirme kodu (10 dk geçerli, tek kullanımlık; QR olarak da gösterilir).
3. Telefon: Diğer → Senkron → QR'ı okut (Google kod tarayıcı) **veya** `todopair1.…` kodunu yapıştır → Eşleştir. Kod yalnızca bir kez kullanılır; 5 yanlış denemede yanar.
4. Senkron otomatik: uygulama açılırken, ağ değişince (30 sn aralıkla), WorkManager ile 15 dakikada bir ve "Şimdi senkronla" ile. Erişilemeyen eş sessizce atlanır; durumu Senkron ekranında "Son senkron / hata" olarak görünür.
5. Dosyalar: toplantı ekleri ve ses kayıtları `files/blobs/<sha256>` altında saklanır, `sync.syncblob` kaydı olarak senkronlanır; baytlar `Range` ile 1 MB parçalar halinde (yarım kalan indirme sürer) iner, PC'nin eksik dosyaları `PUT` ile yüklenir.

## Ekranlar
Bugün (gecikmiş kırmızı üstte) · Yaklaşan · Gelen Kutusu · Matris (uzun bas-sürükle ile öncelik değiştir) · Takvim (ay/hafta) · Projeler/Etiketler/Filtreler · Görev ayrıntısı
(alt görev, kontrol listesi, yorum, hatırlatıcı, tekrar) · Hızlı ekle (canlı çipler, sesle giriş) · Arama · Çöp kutusu · Notlar (Markdown) · Toplantılar (notlar, ek ekle/paylaş, ses kaydı + onay bildirimi) ·
Odak/Pomodoro · Ayarlar (tr/en/ru, tema) · "Bugün" widget'ı · paylaşım hedefi (metin → görev; dosya/görsel/ses → toplantıya ekle).
Kaydırma: sağa = tamamla, sola = yarına ertele.

## Hatırlatıcılar
`reminders.reminder.remind_at` (UTC) için yerel `AlarmManager.setAndAllowWhileIdle` kurulur (veri her değiştiğinde yeniden). Tam-zaman izni gerekmez; Doze'da birkaç dakika kayabilir.
Bildirim izni (Android 13+) ilk açılışta istenir.

## Sorun giderme
| Belirti | Neden / çözüm |
|---|---|
| "unreachable: …" | PC kapalı/farklı ağ, güvenlik duvarı, sunucu `127.0.0.1`'de dinliyor (`0.0.0.0` olmalı). Telefon tarayıcısından `http://PC-IP:8000/sync/v1/hello` açılmalı. |
| HTTP 401 | Saat sapması > 300 sn (iki cihazın saatini otomatik yapın) veya eş silindi: eşleşmeyi kaldırıp yeniden eşleştirin. |
| HTTP 400 `DisallowedHost` / boş sayfa | `ALLOWED_HOSTS` PC'nin LAN IP'sini içermiyor. |
| "pairing refused: HTTP 403" | Kod süresi doldu / kullanıldı / 5 hata: PC'de yeni kod üretin. |
| QR okunmuyor | Google Play Hizmetleri gerekir; kodu elle yapıştırın. |
| Ek "henüz inmedi" | Bayt PC'de yok ya da senkron beklemede; iki taraf bağlanınca iner. |
| Bildirim gelmiyor | Bildirim izni / pil kısıtı; hatırlatıcının `remind_at` değeri gelecekte olmalı. |

## Bilinen sınırlar
* Aynı doğal anahtarlı etiket iki cihazda ayrı yaratılırsa Android, birleşen kaydı eşe **yeniden gönderir** (eş, yerel uuid'yi bilsin diye). Python tarafı aynısını yapmazsa bu görev etiketi o eşte `pending` kalabilir (`apps/sync/apply.py`: takma ad oluşunca `meta.source` boşaltılmalı).
* Karar defteri, makbuz/OCR, e-posta yakalama ve web push Android'de yok. Transkripsiyon yalnızca PC'de (Whisper); Android ses kaydını taşır.
* LAN trafiği HTTP'dir (imzalı, şifresiz); bkz. `docs/SYNC.md` §9.
