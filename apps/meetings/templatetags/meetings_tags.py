from datetime import datetime, time, timedelta

from django import template
from django.utils import timezone

from apps.meetings import selectors, services

register = template.Library()


@register.inclusion_tag("meetings/_strip.html", takes_context=True)
def meetings_today(context):
    """Small strip of today's meetings for the Today page."""
    request = context.get("request")
    if request is None or not request.user.is_authenticated:
        return {"meetings": []}
    tz = services.user_tz(request.user)
    day = timezone.now().astimezone(tz).date()
    start = datetime.combine(day, time.min, tzinfo=tz)
    return {"meetings": list(selectors.between(request.user, start, start + timedelta(days=1)))}
