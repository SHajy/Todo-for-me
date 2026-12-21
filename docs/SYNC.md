# Cihazlar arası senkron — Tel protokolü `v1` (Android istemcisinin sözleşmesi)

Merkezi sunucu YOK. Her cihaz (Windows Django, Android Room) tüm verinin tam kopyasını tutar; cihazlar birbirine
ulaşabildiğinde değişiklikleri doğrudan değiş tokuş eder. Telefon (Android) yalnızca **başlatan taraftır**: Windows'a
bağlanır, `pull` sonra `push` yapar. Windows da eş adresini biliyorsa (5 dk'da bir `sync_now` işi) aynısını yapar.
Tek kullanıcı: iki cihaz aynı sahibin verisini taşır; kullanıcı kimliği tel üzerinde yoktur, eşleşmeyle bağlanır.

## 1. Kimlikler ve saat
* Her kayıt global `uuid` (v4 string) taşır. Tamsayı PK'lar cihaza yereldir ve tel üzerinde asla görünmez.
  İlişkiler (FK, M2M) **uuid** ile yazılır.
* Her cihazın bir `device_id` (UUID string) ve tek yönlü artan mantıksal sayacı vardır. Kayıt her yerel
  değişimde `sync_version = ++counter` alır. Sayaç yalnızca o cihaz içinde anlamlıdır; `cursor` da bunun değeridir.
* Zaman damgaları: UTC, sabit genişlik `YYYY-MM-DDTHH:MM:SS.ffffffZ` (mikrosaniye, daima `Z`). Dize karşılaştırması =
  kronolojik karşılaştırma. Alan saatleri cihaz duvar saatidir (saat kayması kabul edilmiş bir sınırlamadır).
* Tarih `YYYY-MM-DD`, saat `HH:MM:SS`, tarih-saat yukarıdaki biçimde; JSON alanları olduğu gibi.

## 2. Kimlik doğrulama
### 2.1 Eşleşme (bir kez)
1. Cihaz A (Windows, `/sync/` sayfası): tek kullanımlık teklif üretir (`offer_id` UUID, `secret` 32 hex, 10 dk geçerli).
   Kod: `todopair1.` + base64url(JSON, dolgusuz) ; JSON: `{"u": base_url, "o": offer_id, "s": secret, "d": device_id_A, "n": ad}`.
   Aynı kod QR olarak da gösterilir.
2. Cihaz B kodu girer/okutur, `nonceB` (8-64 karakter) üretir ve **imzasız** gönderir:
   `POST {u}/sync/v1/pair` gövde `{"offer_id","device_id":B,"name","base_url":(B'nin adresi veya ""),"nonce":nonceB,"proof"}`
   * `proof = HMAC_SHA256(key=secret_utf8, "pair-req|" + offer_id + "|" + device_id_B + "|" + nonceB)` (hex)
3. A doğrular (sabit zamanlı), `nonceA` üretir, yanıt: `{"device_id":A,"name","nonce":nonceA,"proof":...}`
   * `proof = HMAC(secret, "pair-res|" + offer_id + "|" + device_id_A + "|" + nonceA + "|" + nonceB)` — B bunu doğrulamalı.
4. Her iki taraf: `shared_key_hex = HMAC_SHA256(secret_utf8, "key|" + offer_id + "|" + nonceA + "|" + nonceB)` (hex, 64 karakter).
   Gizli `secret` hiç tele çıkmaz. Teklif tek kullanımlık; 5 yanlış denemede yanar. Hata: `403 {"error":...}`.
5. B, A'yı eş olarak kaydeder (base_url=`u`, device_id=`d`, anahtar). A da B'yi kaydeder.

### 2.2 İmzalı istek (eşleşmeden sonra her şey)
Başlıklar: `X-Sync-Device: <kendi device_id>`, `X-Sync-Timestamp: <unix saniye>`, `X-Sync-Signature: <hex>`
```
signature = HMAC_SHA256(key = bytes.fromhex(shared_key_hex),
                        METHOD + "\n" + path_and_query + "\n" + timestamp + "\n" + sha256_hex(body))
```
`path_and_query` istekte gönderilen tam yol (`/sync/v1/changes?since=0&limit=500`). `body` ham bayt; GET/HEAD için boş.
**İstisna:** `PUT /sync/v1/blob/<sha>` için gövde yerine boş bayt imzalanır (içerik sha256 ile doğrulanır).
Sapma > 300 sn veya yanlış imza → `401 {"error":"unauthorized"}`. İmzalı uçlar CSRF'den muaftır; çerez yoktur.
Ana makine adı `ALLOWED_HOSTS` içinde olmalı (`ALLOWED_HOSTS=*` veya LAN IP'si) ve sunucu `0.0.0.0`'da dinlemelidir.

## 3. Uçlar
| Yöntem | Yol | Açıklama |
|---|---|---|
| GET | `/sync/v1/hello` | imzasız; `{"v":1,"device_id","name"}` |
| POST | `/sync/v1/pair` | imzasız; eşleşme (2.1) |
| GET | `/sync/v1/changes?since=<cursor>&limit=<n≤2000>` | `since`'ten sonra değişen kayıtlar (varsayılan limit 500) |
| POST | `/sync/v1/apply` | toplu birleştirme (gövde ≤ 32 MB) |
| GET/HEAD | `/sync/v1/blob/<sha256>` | dosya baytları, `Range: bytes=a-b` / `a-` / `-n` (206, 416) |
| PUT | `/sync/v1/blob/<sha256>` | bayt yükleme (akış); sha256 uymazsa 400; önce kayıt satırı senkronlanmış olmalı (yoksa 404) |
| GET | `/sync/v1/blobs/missing` | `{"missing":[sha256...]}` — bu cihazın baytlarına ihtiyaç duyduğu dosyalar |

### 3.1 `GET /sync/v1/changes`
```json
{
  "v": 1,
  "device_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
  "cursor": 42,
  "has_more": false,
  "records": [
    {
      "model": "tasks.task",
      "uuid": "6d0f6b3e-3c1d-4b0e-8c57-0f6a5f2f9d11",
      "deleted": false,
      "version": 42,
      "origin": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
      "fields": {
        "created_at": "2026-03-01T08:00:00.000000Z", "deleted_at": null, "title": "Kira öde",
        "description": "", "priority": 2, "status": "todo", "due_date": "2026-04-01", "due_time": null,
        "deadline": null, "estimate_min": null, "recurrence": {"freq": "monthly"}, "recurrence_text": "",
        "my_day_date": null, "waiting_for": "", "follow_up_date": null, "completed_at": null,
        "focus_seconds": 0, "order": 0.0, "client_id": null,
        "project": "0b7d...-uuid-or-null", "section": null, "parent": null,
        "labels": ["2f1c...-label-uuid"]
      },
      "updated_at": {"title": "2026-03-01T08:00:00.123456Z", "due_date": "2026-03-28T09:10:11.000001Z", "...": "..."},
      "origins":    {"title": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "due_date": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb", "...": "..."}
    },
    {"model": "labels.label", "uuid": "2f1c...", "deleted": true, "version": 41,
     "deleted_ts": "2026-03-30T10:00:00.000000Z", "origin": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"}
  ]
}
```
* `fields`, `updated_at`, `origins` aynı anahtar kümesini taşır. `updated_at[f]`/`origins[f]` o alanın son yazıldığı
  zaman ve cihazdır (alan düzeyi LWW saati). Bilinmeyen alanlar yok sayılır (ileri uyumluluk); eksik alan "değişmedi" demektir.
* Kayıtlar `version` artan sırada gelir. `cursor` = sayfadaki son `version` (sayfa yoksa `since`). `has_more=true` ise
  `since=cursor` ile devam edin; **imleci yalnızca sayfa başarıyla uygulandıktan sonra** saklayın.
  Yanıttaki `cursor` < sakladığınız imleç ise eş veritabanı sıfırlanmıştır: `since=0` ile baştan alın (uygulama idempotenttir).
* Yanıttaki `device_id` eşleşme sırasında kaydedilenle aynı olmalıdır; değilse reddedin.
* Sunucu, isteyen eşten gelmiş (`source`) kayıtları geri yollamaz (yankı koruması).
* **Tombstone (iki biçim):**
  1. *Yumuşak silinen* modeller (`deleted_at` alanı olanlar): normal kayıt, `fields.deleted_at` dolu.
  2. *Kalıcı silinen* modeller: `"deleted": true`, `deleted_ts`, `origin`; `fields` yok.

### 3.2 `POST /sync/v1/apply`
İstek: `{"v":1,"device_id":"<gönderen>","records":[ ...3.1'deki kayıtlar... ]}` (önerilen parça: 200 kayıt).
Yanıt: `{"v":1,"device_id":"<alıcı>","applied":n,"noop":n,"pending":n,"rejected":[{"model","uuid","reason"}]}`.
`400` biçim hatası (sürüm ≠ 1, kayıtlar liste değil). Reddedilen kayıtlar toplu işi bozmaz.
Bir kayıt henüz gelmemiş bir kayda atıf yapıyorsa `pending` sayılır; sunucu saklar ve sonraki `apply`'larda
yeniden dener. İstemci de aynısını yapmalıdır (bkz. 6).

## 4. Modeller ve alanlar (`model` = Django `app_label.modelname`)
Ortak: her kayıtta `created_at` (DateTime, yalnızca yaratımda anlamlı). `deleted_at` yalnızca *yumuşak* modellerde.
`→uuid` = ilişki alanı değeri hedef kaydın uuid'si veya `null`. M2M = uuid listesi (sıralı, tekrarsız).

| model | silme | alanlar |
|---|---|---|
| `projects.project` | yumuşak | name, color, is_favorite, is_archived, view, order, parent→projects.project |
| `projects.section` | yumuşak | name, order, project→projects.project (zorunlu) |
| `labels.label` | kalıcı | name, color, is_favorite — doğal anahtar: `name` |
| `tasks.task` | yumuşak | title, description, priority(1-4), status(todo/doing/waiting/done), due_date, due_time, deadline, estimate_min, recurrence(JSON), recurrence_text, my_day_date, waiting_for, follow_up_date, completed_at, focus_seconds, order, client_id, project→projects.project, section→projects.section, parent→tasks.task, labels[]→labels.label |
| `tasks.checklistitem` | kalıcı | text, done, order, task→tasks.task (zorunlu) |
| `tasks.comment` | yumuşak | body, task→tasks.task (zorunlu) |
| `filters.savedfilter` | kalıcı | name, query, color, is_favorite |
| `notes.note` | yumuşak | title, body, pinned, archived, task→tasks.task, project→projects.project, labels[]→labels.label |
| `notes.decision` | yumuşak | what, why, alternatives, decided_on, decided_by, status, superseded_by→notes.decision, task, project, note→notes.note |
| `calendars.holiday` | kalıcı | date, name, kind, is_estimated — doğal anahtar: `date`+`name` |
| `calendars.deadlinerule` | yumuşak | name, freq, day, month, year, shift_if_holiday, days_before, priority, enabled |
| `reminders.reminder` | kalıcı | kind, minutes_before, remind_at, use_in_app, use_email, use_push, email_sent_at, push_sent_at, seen_at, task→tasks.task (zorunlu) |
| `sync.syncblob` | kalıcı | sha256, size, content_type, name — doğal anahtar: `sha256` (sunucu uuid'si deterministik üretir; istemci kendi uuid'sini kullanabilir, çakışma takma adla birleşir) |
| `meetings.*` | yumuşak/kalıcı | `apps/meetings/models.py` alanları; otomatik olarak aynı kurallarla taşınır (SyncedModel'den türeyen her kullanıcı modeli) |

Taşınmayanlar (türetilmiş/yerel): `id`, `user`, `updated_at` (alıcı kayıt zamanını en yeni alan saatine ayarlar),
`search_text` (alıcı yeniden üretir), `sync_version`, `SyncBlob.present` (bayt bu cihazda var mı).
`DeadlineRuleRun` (tekrar-üretim kaydı) senkronlanmaz.

## 5. Çakışma kuralları (alıcı uygular; sonuç sıra bağımsızdır)
1. **Alan düzeyinde son yazan kazanır.** Alan saati çifti `(updated_at[f], origins[f])`; büyük olan kazanır.
   Zaman damgası eşitse `origin` dizesi **büyük olan** (ordinal karşılaştırma) kazanır. Aynı çift = değişiklik yok.
2. Kazanan alanlar yerel kayda yazılır; kaybeden alanlar dokunulmaz (iki cihaz farklı alanları düzenlerse ikisi de korunur).
3. **Silme düzenlemeyi ancak daha yeniyse yener** (yumuşak): birleşmeden sonra `deleted_at` doluysa ve diğer herhangi bir
   alanın saati `deleted_at` saatinden **büyükse**, `deleted_at=null` yapılır (kayıt dirilir) ve `updated_at.deleted_at` o
   alanın saatine, `origins.deleted_at` o alanın origin'ine ayarlanır. `deleted_at` alanının saati, doluyken `deleted_at` değerinin kendisidir;
   aynı yerel yazımdaki tüm alanlar da bu saati taşır (silme "sonradan düzenlenmiş" görünmez).
   *Kalıcı* silmede: yerel kayıtta `max(updated_at) > deleted_ts` ise düzenleme kazanır (kayıt kalır, geri yayılır); aksi halde
   satır silinir ve tombstone saklanır. Tombstone varken gelen kayıt, `max(updated_at) > deleted_ts` değilse yok sayılır;
   değilse kayıt yeniden yaratılır.
4. **Tekrarlayan görev tamamlama**: yerinde ilerletme (`due_date`, `my_day_date`, `status`, `deadline`) olduğundan aynı
   tekrarı iki cihazda tamamlamak aynı yeni `due_date`'i üretir; LWW tek ilerleme bırakır, kopya görev oluşmaz.
5. **Doğal anahtar çakışması** (aynı `name` etiketi iki cihazda ayrı yaratıldı): alıcı yerel satırı korur, gelen uuid için
   `alias → yerel uuid` kaydeder; sonraki atıflar (task.labels vb.) takma ad üzerinden çözülür, alanlar 1. kuralla birleşir.
6. **Sahiplik**: alıcı yalnızca eşleşmeyi yapan kullanıcının kayıtlarını yazar; başka kullanıcıya ait bir uuid
   `rejected` ("foreign owner") olur. Bilinmeyen `model` → `rejected`.
7. **İdempotans**: aynı toplu iş tekrar uygulanırsa hiçbir şey değişmez (`applied=0`).
8. İlişki hedefi kalıcı silinmişse: boş bırakılabilir (nullable) FK `null` olur; zorunlu FK'li kayıt atlanır (noop);
   M2M listesinden çıkarılır. Hedef henüz bilinmiyorsa kayıt `pending` kalır.

## 6. Eş döngüsü (istemci algoritması)
```
reconcile()                                  # Android: Room'da sync_version/alan saatlerini güncelle
cursor = peer.last_pulled[remote_device_id] or 0
loop: GET changes?since=cursor  -> tek işlemde apply(records) + imleci sakla (başarıda) ; until !has_more
since = peer.last_pushed
loop: kendi değişen kayıtlarını (sync_version > since, kaynağı bu eş olmayanlar) 200'lük gruplarla POST apply ;
      başarıda last_pushed'i ilerlet
GET blobs/missing -> her sha için PUT blob ; sha256'sı eksik kendi kayıtların için GET blob (Range ile devam)
```
Yerel yazımda istemci: kaydın `sync_version = ++counter`, değişen her alanın `updated_at[f] = now`, `origins[f] = kendi device_id`
(silmede `deleted_at` değeri = now; kalıcı silmede tombstone `deleted_ts=now`). Bir kayıt başka eşten uygulandığında da
`sync_version` yeni değer alır (böylece üçüncü cihaza iletilir) ve `source = o eş` işaretlenir; birleşik durum gelenle
birebir aynıysa o eşe geri gönderilmez.
Android istemcisi: `pending` kayıtları (atıfı çözülemeyenler) kalıcı saklayıp her `apply`'da yeniden denemeli;
`updated_at`'i yerel sıralama için kullanıyorsa en yeni alan saatine eşitlemeli.

## 7. Blob / ek dosya arayüzü (toplantı sesi, ekler)
* Dosyalar içerik adresli: kimlik = `sha256` (küçük harf hex). Kayıt (`sync.syncblob`) normal kayıt gibi taşınır; baytlar
  yalnızca `/sync/v1/blob/<sha256>` ile.
* İndirme: `GET` (+ `Range: bytes=<n>-`). `206 Content-Range: bytes a-b/size`; `200` tam; `416` aralık dışı; `404` yok.
  Yarım kalan indirme kaldığı yerden sürer; bitince sha256 doğrulanır, uymazsa dosya atılır.
* Yükleme: `PUT` gövde = ham bayt; `201`. Python: `apps.sync.blobs.store(user, bytes|fileobj, name=, content_type=)` →
  `SyncBlob` (alanında `sha256`); `blobs.open_blob(user, sha)`; diğer uygulamalar kendi satırında yalnızca `sha256` saklar.

### 7.1 Dosya sahibi istemci blob'u nasıl kaydeder (ör. toplantı ekleri/sesi)
1. Dosyayı yerelde sakla, sonra `blobs.store(user, fileobj, name=, content_type=)` ile `sync.syncblob` satırını + baytı kaydet
   (Android: kendi `SyncBlob` kaydını `sha256` ile üret, uuid = uuid5 (`blobs.blob_uuid`) ya da rastgele; takma adla birleşir).
2. Kendi satırında (`meetings.meetingattachment`) `sha256` + `size` + `original_name` taşı. **Yerel dosya adı (`stored_name`)
   ve `file_present` senkronlanmaz** (`SYNC_EXCLUDE`); karşı cihaz satırı `file_present=false` ile alır.
3. Peer'in blob fazı eksik baytları `GET /sync/v1/blob/<sha>` ile indirir (sha256 doğrulanır), sonra
   `blobs.on_arrival` geri çağrıları yerel dosyayı yeni rastgele adla üretir ve `file_present=true` yapar.
   Bayt gelene kadar arayüz "Dosya henüz indirilmedi" gösterir, indirme uçları 409 döner.
4. Yazıya çevirme yalnızca sesi **kaydeden** cihazda kuyruğa girer; senkronlanan `status=done` transkript yeniden çalıştırılmaz,
   sesi bu cihazda olmayan kayıt atlanır.

## 8. Test vektörleri
İmza (`key=00`×32): `GET /sync/v1/changes?since=0`, ts `1700000000`, boş gövde →
`384ec232e42fa8013c047d061afc107c5fc335beeb3153e8a48c0c0c31415b67`

İmza (`key=0f`×32): `POST /sync/v1/apply`, ts `1700000000`, gövde `{"v":1,"records":[]}` →
`8f981b5e7b3ded695798d8100c49f480ce0015bd177a68c24133291ea69f16c3`

Eşleşme: `secret="s3cret"`, `offer_id=11111111-1111-1111-1111-111111111111`, `device_A=aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa`,
`device_B=bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb`, `nonceA=nonceA-1234567890`, `nonceB=nonceB-1234567890`
* `request proof` = `7faf47b0cbc24be5098a579b5e66dc4db2a8882f77b4c06a608fa6ccc6684e6f`
* `response proof` = `b153606c458e61d449ca734a804bc7126f8d2e80e159021d618a8565e1daeaf6`
* `shared_key` = `62203f110cf39d2b121d882e6b6c8076f54ca199b0165a6c42f6095a28f2f044`

Alan çakışması: A: `title` @`...T10:00:00.000000Z` origin `bbbb…`; B: `title` @ aynı an origin `aaaa…` → `bbbb…` kazanır.
Silme/düzenleme: `deleted_at`=`T10:00:05Z`, `title` saati `T10:00:09Z` → kayıt diriltilir (`deleted_at=null`, saat=`T10:00:09Z`);
`title` saati `T10:00:02Z` ise silinmiş kalır.
(Python testleri: `apps/sync/tests/` — `test_convergence.py` bu kuralları iki simüle cihazla kanıtlar.)

## 9. İşletim
* `python manage.py sync_now [--peer AD]` — adresi olan tüm eşlerle (pull→push→blob). Erişilemeyen eş sessizce atlanır,
  `Peer.last_error` yazılır. django-q2 çizelgesi `sync-all-peers` (5 dk) aynısını yapar (`apps.sync.jobs.sync_all`).
* `python manage.py sync_listen` — UDP 47017 keşif yanıtlayıcısı; `/sync/?ara=1` sayfası yakındaki cihazları önerir.
  Her zaman elle adres girilebilir.
* Güvenlik notu: LAN'da trafik HTTP'dir; yük şifreli değildir, ancak imzalıdır. Dışarıya açacaksanız TLS (ters vekil) kullanın.
  `shared_key` yerel veritabanında düz saklanır (cihaz diski güvenilir kabul edilir).
