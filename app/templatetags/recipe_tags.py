from django import template

from app.presentation import format_quantity as _format_quantity


register = template.Library()


@register.filter
def format_quantity(value):
    return _format_quantity(value)
