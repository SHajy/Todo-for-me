from django import template

from apps.core.flags import is_enabled

register = template.Library()


@register.simple_tag
def flag_enabled(name):
    """{% flag_enabled "telegram" as on %}"""
    return is_enabled(name)
