from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def dt(value):
    """Tunisian dinar: 1 250 DT, or 12,500 DT when millimes matter."""
    if value in (None, ''):
        return ''
    value = Decimal(value)
    whole = value == value.to_integral_value()
    text = f'{value:,.0f}' if whole else f'{value:,.3f}'
    text = text.replace(',', ' ').replace('.', ',')
    return f'{text} DT'


@register.filter
def stars(value):
    """'4,3' style average (or '' when no rating)."""
    if value is None:
        return ''
    return f'{value:.1f}'.replace('.', ',')


@register.simple_tag
def star_row(value):
    """Five-character star string for a rating, rounded to the nearest whole star."""
    n = int(round(value or 0))
    return '★' * n + '☆' * (5 - n)


@register.simple_tag(takes_context=True)
def page_url(context, number):
    qs = context.get('querystring') or ''
    return f'?{qs}&page={number}' if qs else f'?page={number}'


@register.filter
def get_count(mapping, key):
    try:
        return mapping.get(key, 0)
    except AttributeError:
        return 0
