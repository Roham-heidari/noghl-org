from django import template
from datetime import date, datetime


register = template.Library()

_PERSIAN_DIGITS = '۰۱۲۳۴۵۶۷۸۹'
_ARABIC_DIGITS = '0123456789'
_TRANS = str.maketrans(_ARABIC_DIGITS, _PERSIAN_DIGITS)


def _group_thousands(value):
    """عدد را به گروه‌های سه رقمی با ویرگول (,) تبدیل می‌کند."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return str(value)
    sign = '-' if n < 0 else ''
    s = str(abs(n))
    parts = []
    while len(s) > 3:
        parts.append(s[-3:])
        s = s[:-3]
    parts.append(s)
    return sign + ','.join(reversed(parts))


@register.filter
def persian_number(value):
    """تبدیل اعداد انگلیسی به اعداد فارسی با جداساز هزارگان (ویرگول)"""
    if value is None:
        return ''
    return _group_thousands(value).translate(_TRANS)


@register.filter
def price_comma(value):
    """نمایش قیمت با جداساز هزارگان (مثلاً ۵۰۰,۰۰۰)"""
    if value is None:
        return ''
    return _group_thousands(value).translate(_TRANS)


@register.filter
def make_list(value):
    """تبدیل رشته/Quantity به لیستی از کاراکترها (برای تکرار در قالب، مثلاً ستاره-rated)."""
    if value is None:
        return []
    return list(str(value))


@register.filter
def persian_date(value):
    """تبدیل تاریخ میلادی به تاریخ شمسی (فارسی)"""
    if value is None:
        return ''
    if isinstance(value, datetime):
        value = value.date()
    if not isinstance(value, date):
        return value
    jy, jm, jd = gregorian_to_jalali(value.year, value.month, value.day)
    return f'{jy}/{jm:02d}/{jd:02d}'


_JALALI_MONTHS = [
    'فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور',
    'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند',
]


@register.filter
def persian_date_long(value):
    """تاریخ شمسی با نام ماه فارسی، مثلاً ۲۳ مرداد ۱۴۰۴"""
    if value is None:
        return ''
    if isinstance(value, datetime):
        value = value.date()
    if not isinstance(value, date):
        return value
    jy, jm, jd = gregorian_to_jalali(value.year, value.month, value.day)
    return f'{jd} {_JALALI_MONTHS[jm - 1]} {jy}'


def gregorian_to_jalali(y, m, d):
    gy = y - 1600
    gm = m - 1
    gd = d - 1

    g_day_no = 365 * gy + (gy + 3) // 4 - (gy + 99) // 100 + (gy + 399) // 400
    g_day_no += [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334][gm]
    if gm > 1 and ((y % 4 == 0 and y % 100 != 0) or y % 400 == 0):
        g_day_no += 1
    g_day_no += gd

    j_day_no = g_day_no - 79

    j_np = j_day_no // 12053
    j_day_no = j_day_no % 12053

    jy = 979 + 33 * j_np + 4 * (j_day_no // 1461)
    j_day_no %= 1461

    if j_day_no >= 366:
        jy += (j_day_no - 1) // 365
        j_day_no = (j_day_no - 1) % 365

    jm = j_day_no // 30 + 1
    jd = j_day_no % 30 + 1

    return jy, jm, jd
