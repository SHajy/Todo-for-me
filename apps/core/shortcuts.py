"""Single source of truth for keyboard shortcuts.

The UI serialises SHORTCUTS into a JSON data block (no inline script) and the same
list renders the help dialog, so JS handlers and documentation can never drift.

`keys` is a list of key presses: ["q"] or a sequence ["g", "t"].
`action` is handled by static/src/js/80-shortcuts.js; "nav:<name>" navigates to the
UI route named <name> (resolved server side into NAV_URLS).
"""
from django.utils.translation import gettext_lazy as _

GROUP_GENERAL = _("Genel")
GROUP_NAV = _("Gezinme")
GROUP_TASK = _("Görev")

SHORTCUTS = [
    {"id": "quickadd", "keys": ["q"], "action": "quickadd", "group": GROUP_GENERAL,
     "label": _("Hızlı ekle")},
    {"id": "palette", "keys": ["mod+k"], "action": "palette", "group": GROUP_GENERAL,
     "label": _("Komut paleti")},
    {"id": "search", "keys": ["/"], "action": "nav:search", "group": GROUP_GENERAL,
     "label": _("Ara")},
    {"id": "help", "keys": ["?"], "action": "help", "group": GROUP_GENERAL,
     "label": _("Kısayolları göster")},
    {"id": "escape", "keys": ["Escape"], "action": "escape", "group": GROUP_GENERAL,
     "label": _("Kapat / seçimi kaldır")},
    {"id": "go_today", "keys": ["g", "t"], "action": "nav:today", "group": GROUP_NAV,
     "label": _("Bugün'e git")},
    {"id": "go_inbox", "keys": ["g", "i"], "action": "nav:inbox", "group": GROUP_NAV,
     "label": _("Gelen Kutusu'na git")},
    {"id": "go_upcoming", "keys": ["g", "u"], "action": "nav:upcoming", "group": GROUP_NAV,
     "label": _("Yaklaşan'a git")},
    {"id": "go_matrix", "keys": ["g", "m"], "action": "nav:matrix", "group": GROUP_NAV,
     "label": _("Matris'e git")},
    {"id": "go_calendar", "keys": ["g", "c"], "action": "nav:calendar", "group": GROUP_NAV,
     "label": _("Takvim'e git")},
    {"id": "next", "keys": ["j"], "action": "next", "group": GROUP_TASK,
     "label": _("Sonraki görev")},
    {"id": "prev", "keys": ["k"], "action": "prev", "group": GROUP_TASK,
     "label": _("Önceki görev")},
    {"id": "complete", "keys": ["x"], "action": "complete", "group": GROUP_TASK,
     "label": _("Tamamla")},
    {"id": "edit", "keys": ["e"], "action": "edit", "group": GROUP_TASK,
     "label": _("Düzenle")},
    {"id": "open", "keys": ["Enter"], "action": "open", "group": GROUP_TASK,
     "label": _("Ayrıntıyı aç")},
    {"id": "delete", "keys": ["Delete"], "action": "delete", "group": GROUP_TASK,
     "label": _("Sil")},
    {"id": "snooze", "keys": ["s"], "action": "snooze", "group": GROUP_TASK,
     "label": _("Yarına ertele")},
]

# UI route names used by "nav:" actions and the command palette.
NAV_ROUTES = ["inbox", "today", "upcoming", "matrix", "calendar", "dashboard",
              "focus", "filters", "trash", "search"]


def grouped():
    """[(group_label, [shortcut, ...]), ...] preserving declaration order."""
    out, index = [], {}
    for sc in SHORTCUTS:
        key = str(sc["group"])
        if key not in index:
            index[key] = []
            out.append((sc["group"], index[key]))
        index[key].append(sc)
    return out
