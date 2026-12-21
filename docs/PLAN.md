# Todo — Uygulama Planı ve Ortak Sözleşme

Kaynak: `Todo_uygulaması_sıfırdan_yazım_istemi_ERPsiz.docx` (Django + HTMX + Alpine + Tailwind, tek kullanıcı, ERP'siz).
Platformlar: **Windows** (yerel sunucu + başlatıcı, PWA) ve **Android** (WebView sarmalayıcı APK + PWA).

## Bu teslimatın kapsamı (belgenin aşama 1–6 + 12'sinin çekirdeği)
Görevler, projeler, bölümler, etiketler, hızlı ekleme ayrıştırıcısı (TR+EN), tekrar motoru,
filtre sorgu dili + kayıtlı filtreler, arama, Gelen Kutusu/Bugün/Yaklaşan, Pano, Eisenhower matrisi,
takvim, odak (Pomodoro), komut paleti, kısayollar, geri al, çöp kutusu, açık/koyu tema, PWA,
Android sarmalayıcı, Windows başlatıcılar. Sonraya bırakılan: OCR, web push, e-postadan görev,
şifreli yedek, notlar/karar defteri, ana pano widget'ları (docs/ROADMAP kısmı).

## Katmanlar (zorunlu)
models.py = veri · selectors.py = okuma (daima `scoped(qs, user)`) · services.py = yazma + iş mantığı ·
views/api = ince katman (CoreError → 404/400/409). Uygulamalar birbirinin modelini view'da import etmez.
Saf mantık (Django'suz): `apps/tasks/parsing/` (hızlı ekleme), `apps/tasks/recurrence.py`, `apps/filters/query.py`.

## Sahiplik (ajanlar aynı dosyaya dokunmaz)
- **Ajan A (backend)**: `apps/tasks/{parsing/,recurrence.py,selectors.py,services.py,tests/}`,
  `apps/projects/{selectors,services,tests}`, `apps/labels/...`, `apps/filters/{query.py,compile.py,selectors,services,tests}`,
  `apps/api/**` (DRF, /api/v1/), `apps/core/{management,tests}`. Sözleşmedeki imzaları DEĞİŞTİRMEZ, yalnızca doldurur.
- **Ajan B (ön yüz/platform)**: `apps/ui/**`, `templates/**`, `static/**`, `package.json`/Tailwind, `android/**`,
  `windows/**`, `.github/workflows/android.yml`. UI yalnızca service/selector çağırır.

## Service/selector sözleşmesi (imza sabit)
```
apps/tasks/services.py
  quick_add(user, text: str, client_id: UUID|None=None) -> tuple[Task, bool]   # bool=created
  create_task(user, *, title, **fields) -> Task
  update_task(user, task_id, **fields) -> Task
  complete_task(user, task_id, expected_due_date: date|None=None) -> Task    # tekrarlıysa tarihi ilerletir; çift tık 409 ConflictError
  uncomplete_task(user, task_id) -> Task
  delete_task(user, task_id) -> None          # soft delete
  restore_task(user, task_id) -> Task
  snooze_task(user, task_id, to: date) -> Task
  move_task(user, task_id, *, project_id=None, section_id=None, order=None) -> Task
  add_to_my_day(user, task_id) -> Task
  bulk_action(user, ids: list[int], action: str, **kw) -> int   # complete|move|reschedule|label|delete
apps/tasks/selectors.py
  inbox(user), today(user, today: date), upcoming(user, today, days=7), overdue(user, today),
  by_project(user, project_id), by_label(user, label_id), trash(user), search(user, q), get_task(user, id)
  counts(user, today) -> dict(inbox, today, overdue, upcoming)
apps/projects/services.py: create_project, update_project, archive_project, delete_project, create_section...
apps/labels/services.py: create_label, update_label, delete_label
apps/filters/services.py: create_filter, ...; filters/selectors.py: run_filter(user, query, today) -> QuerySet
apps/filters/query.py: parse(query: str) -> AST ; raises FilterSyntaxError(message, pos)
```
Hata türleri: `apps.core.errors`. Arama: `apps.core.text.fold`. Başka kullanıcının kaydı = ObjectNotFoundError.

## Tasarım (Ajan B)
Modern, sade, yoğun ama ferah. Tailwind v4 (derlenmiş CSS repoda), Geist yazı tipi yerelden, indigo vurgu,
açık/koyu tema (sistemi izler + elle), tamamlama animasyonu, 375px alt sekme çubuğu + büyük "+" ,
masaüstünde sol kenar çubuğu + liste + sağ detay paneli. CDN YOK. Satır içi script YOK.
