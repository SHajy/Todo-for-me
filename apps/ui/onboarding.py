"""First login: create exactly three 'how to use' sample tasks (no fake data beyond that)."""
from django.utils.translation import gettext as _

from apps.tasks import services
from apps.tasks.models import Task


def create_sample_tasks(user):
    if Task.all_objects.filter(user=user).exists():
        return 0
    samples = [
        _("Hızlı ekle: q tuşuna basın ve «yarın 15:00 rapor yaz #İş !1» yazın"),
        _("Bu görevi tamamlamak için sola/sağa kaydırın veya x tuşuna basın"),
        _("Ctrl+K ile komut paletini, ? ile tüm kısayolları açın"),
    ]
    for title in samples:
        services.create_task(user, title=title)
    return len(samples)
