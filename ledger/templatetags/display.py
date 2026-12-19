from django import template

register = template.Library()


@register.filter
def duration(minutes):
    hours, rest = divmod(minutes, 60)
    return f"{hours} ч {rest:02} мин"
