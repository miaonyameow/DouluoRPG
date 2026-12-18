"""Proleptic Gregorian dates, including eras beyond datetime.MAXYEAR."""

import calendar
import re
from app.services.catalog_service import extract_year_from_date, extract_month_from_date


def day_number(y, m=1, d=1):
    prior = y - 1
    return (
        prior * 365 + calendar.leapdays(1, y) + sum(calendar.monthrange(y, i)[1] for i in range(1, m)) + d
    )


def ordinal(date, era="douluo_1"):
    if not date:
        return None
    y = extract_year_from_date(date, era)
    m = extract_month_from_date(date) or 1
    day = re.search(r"(\d{1,2})\s*日", date)
    return day_number(y, m, min(int(day[1]) if day else 1, calendar.monthrange(y, m)[1]))


def advance(text, days):
    match = re.search(r"(\d{1,6})年(\d{1,2})月(?:(\d{1,2})日)?", text)
    if not match:
        return None
    y, m, d = (int(v or 1) for v in match.groups())
    if not 1 <= m <= 12 or not 1 <= d <= 31 or days < 0:
        return None
    d = min(d, calendar.monthrange(y, m)[1]) + days
    while d > calendar.monthrange(y, m)[1]:
        d -= calendar.monthrange(y, m)[1]
        y, m = y + m // 12, m % 12 + 1
    return text[: match.start()] + f"{y}年{m}月{d}日"

def label(n):
    """Inverse ordinal for time-stamped events inside a batch."""
    y=max(1,int((n-1)/365.2425)+1)
    while day_number(y)>n:y-=1
    while day_number(y+1)<=n:y+=1
    return advance(f"斗罗历{y}年1月1日",n-day_number(y))
