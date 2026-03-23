from django import template

register = template.Library()

@register.filter
def multiply(value, arg):
    """Multiply the value by the argument"""
    try:
        return float(value) * float(arg)
    except (ValueError, TypeError):
        return 0

@register.filter
def floatformat(value, arg=0):
    """Format float value"""
    try:
        return format(float(value), f'.{arg}f')
    except (ValueError, TypeError):
        return value