from django import template

from .. import level

register = template.Library()


@register.inclusion_tag("market/level_badge.html")
def level_badge(user, size="sm"):
    """{% level_badge user %} → 'Lv.12 당근' 배지"""

    return {"info": level.info_for(user), "size": size}
