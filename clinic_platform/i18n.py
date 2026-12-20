"""Arabic-first formatting helpers (Eastern Arabic numerals, money, time)."""
from datetime import datetime

_AR = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
_WEST = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو",
             "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
WEEKDAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def to_arabic_digits(value):
    return str(value).translate(_AR)


def to_western_digits(value):
    return str(value).translate(_WEST)


def format_money(amount, currency="ج.م"):
    return f"{to_arabic_digits(f'{amount:,.2f}')} {currency}"


def format_time(dt):
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    hour = dt.hour % 12 or 12
    suffix = "صباحًا" if dt.hour < 12 else "مساءً"
    return f"{to_arabic_digits(hour)}:{to_arabic_digits(f'{dt.minute:02d}')} {suffix}"


def format_date_ar(dt):
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    return (f"{WEEKDAYS_AR[dt.weekday()]} {to_arabic_digits(dt.day)} "
            f"{MONTHS_AR[dt.month-1]} {to_arabic_digits(dt.year)}")


def minutes_label(minutes):
    minutes = int(round(minutes))
    if minutes < 60:
        return f"{to_arabic_digits(minutes)} دقيقة"
    hours, rest = divmod(minutes, 60)
    label = f"{to_arabic_digits(hours)} ساعة"
    if rest:
        label += f" و{to_arabic_digits(rest)} دقيقة"
    return label
