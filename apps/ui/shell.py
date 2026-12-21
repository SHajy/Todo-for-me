"""Context shared by every authenticated page (sidebar, palette, shortcuts)."""
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _l

from apps.core import shortcuts
from apps.ui import queries

NAV_LABELS = {
    "inbox": _l("Gelen Kutusu"), "today": _l("Bugün"), "upcoming": _l("Yaklaşan"), "matrix": _l("Matris"),
    "calendar": _l("Takvim"), "dashboard": _l("Pano"), "focus": _l("Odak"), "filters": _l("Filtreler"),
    "trash": _l("Çöp"), "search": _l("Ara"),
}


def nav_urls():
    return {name: reverse(f"ui:{name}") for name in shortcuts.NAV_ROUTES}


def shortcuts_payload():
    return [{"id": s["id"], "keys": s["keys"], "action": s["action"], "label": str(s["label"])}
            for s in shortcuts.SHORTCUTS]


def palette_payload():
    urls = nav_urls()
    items = [{"id": f"nav-{n}", "label": _("Git: %(page)s") % {"page": NAV_LABELS[n]},
              "url": urls[n], "kind": "nav"} for n in shortcuts.NAV_ROUTES if n != "search"]
    items += [
        {"id": "act-add", "label": _("Hızlı ekle"), "action": "quickadd", "kind": "action"},
        {"id": "act-theme", "label": _("Temayı değiştir"), "action": "theme", "kind": "action"},
        {"id": "act-help", "label": _("Kısayolları göster"), "action": "help", "kind": "action"},
    ]
    return items


def js_strings():
    return {
        "undo": _("Geri al"), "close": _("Kapat"),
        "queued": _("Çevrimdışı kaydedildi, bağlantı gelince eklenecek"),
        "synced": _("Bekleyen görevler eklendi"),
        "voice_unsupported": _("Bu tarayıcı sesli girişi desteklemiyor"),
        "voice_listening": _("Dinleniyor…"), "error": _("Bir şey ters gitti"),
        "no_results": _("Sonuç yok"), "empty_text": _("Bir şey yazın"),
        "dnd_pick": _("%(item)s seçildi. Hedefi ok tuşlarıyla seçin, Enter ile bırakın, Esc ile vazgeçin."),
        "dnd_over": _("Hedef: %(target)s"), "dnd_drop": _("%(item)s taşındı: %(target)s"),
        "dnd_cancel": _("Taşıma iptal edildi"),
        "focus_work": _("Odaklan"), "focus_break": _("Mola"),
        "focus_done": _("Seans tamamlandı"), "focus_saved": _("Odak süresi kaydedildi"),
        "completed": _("Görev tamamlandı"), "snoozed": _("Yarına ertelendi"),
        "theme_dark": _("Koyu tema"), "theme_light": _("Açık tema"),
        "search": _("Ara"), "moved_today": _("Görevler bugüne taşındı"),
        "offline": _("Çevrimdışısınız"), "online": _("Tekrar çevrimiçisiniz"),
    }


def js_urls():
    return {
        "task_action": reverse("ui:task_action", args=[0, "ACTION"]).replace("ACTION", "ACTION"),
        "quick_add": reverse("ui:quick_add"), "counts": reverse("ui:counts"),
        "search_json": reverse("ui:search_json"), "search": reverse("ui:search"),
    }


def js_data():
    return {"shortcuts": shortcuts_payload(), "palette": palette_payload(), "nav": nav_urls(),
            "i18n": js_strings(), "urls": js_urls(), "today": timezone.localdate().isoformat()}


def shell_context(request, active, **extra):
    user = request.user
    day = timezone.localdate()
    ctx = {
        "active": active,
        "today": day,
        "counts": queries.counts(user, day),
        "sidebar_projects": list(queries.projects(user)),
        "sidebar_labels": list(queries.labels(user)),
        "sidebar_filters": list(queries.saved_filters(user)),
        "shortcut_groups": shortcuts.grouped(),
        "js_data": js_data(),
        "theme": request.COOKIES.get("theme", ""),
    }
    ctx.update(extra)
    return ctx


def page(request, template, active, **extra):
    return render(request, template, shell_context(request, active, **extra))
