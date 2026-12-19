import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import requests
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import ParseError, fromstring
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db.models import Q, Sum
from django.db.models.functions import TruncMonth
from django.utils.timezone import localdate

from .models import Payment, RateGoal, TimeEntry


def read_rates(url, params, day):
    response = requests.get(url, params=params, timeout=(3, 4))
    response.raise_for_status()
    root = fromstring(response.content)
    # Запрос без параметров может вернуть уже опубликованный курс на завтра.
    if params is None and root.get("Date") != day.strftime("%d.%m.%Y"):
        raise ValueError("Курс относится к другой дате")
    rates = {}
    for row in root.findall("Valute"):
        code = row.findtext("CharCode")
        if code not in ("USD", "EUR"):
            continue
        value = Decimal(row.findtext("Value", "").replace(",", "."))
        nominal = int(row.findtext("Nominal", "0"))
        if nominal > 0 and value.is_finite() and value > 0:
            rates[code] = value / nominal
    return rates


def exchange_rate(currency, day):
    if currency == "RUB":
        return Decimal(1)
    key = f"cbr:{day.isoformat()}"
    rates = cache.get(key, {})
    if currency in rates:
        return rates[currency]

    official = "https://www.cbr.ru/scripts/XML_daily.asp"
    sources = [(official, {"date_req": day.strftime("%d/%m/%Y")})]
    if day == localdate():
        sources.extend(
            [(official, None), ("https://www.cbr-xml-daily.ru/daily.xml", None)]
        )
    for url, params in sources:
        try:
            rates = read_rates(url, params, day)
        except (
            requests.RequestException,
            ParseError,
            DefusedXmlException,
            InvalidOperation,
            ValueError,
        ):
            continue
        if currency in rates:
            cache.set(key, rates, timeout=3600)
            return rates[currency]
    raise ValidationError(
        "Не удалось получить курс ЦБ на эту дату. Проверьте дату или повторите попытку позже."
    )


def money(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def net_rubles(amount, rate, fee_percent):
    return money(amount * (100 - fee_percent) * rate / 100)


def previous_fees(user):
    fees = {}
    payments = Payment.objects.filter(order__client__owner=user).order_by("-pk")
    for platform, percent in payments.values_list("platform", "fee_percent"):
        fees.setdefault(platform, str(percent))
    return fees


def filter_orders(orders, filters):
    if filters["client"]:
        orders = orders.filter(client=filters["client"])
    if filters["status"]:
        orders = orders.filter(status=filters["status"])
    if filters["q"]:
        # SQLite использует re для iregex, а LIKE не учитывает регистр кириллицы.
        pattern = re.escape(filters["q"])
        orders = orders.filter(
            Q(title__iregex=pattern) | Q(client__name__iregex=pattern)
        )
    return orders


def hourly_rate(income, minutes):
    return money(income * 60 / minutes) if minutes else None


def summary(orders):
    payments = Payment.objects.filter(order__in=orders)
    times = TimeEntry.objects.filter(order__in=orders)
    income = payments.aggregate(total=Sum("rubles", default=0))["total"]
    minutes = times.aggregate(total=Sum("minutes", default=0))["total"]
    missing = (
        orders.filter(payment__isnull=False, timeentry__isnull=True).distinct().count()
    )
    return {
        "income": income,
        "minutes": minutes,
        "hourly": hourly_rate(income, minutes),
        "missing": missing,
    }


def totals(orders):
    # Две отдельные выборки, иначе при JOIN каждый платёж повторится для каждой записи времени.
    rows = list(orders.prefetch_related("payment_set", "timeentry_set"))
    income = Decimal(0)
    minutes = 0
    for order in rows:
        order.income = sum((p.rubles for p in order.payment_set.all()), Decimal(0))
        order.minutes = sum(t.minutes for t in order.timeentry_set.all())
        order.hourly = hourly_rate(order.income, order.minutes)
        income += order.income
        minutes += order.minutes
    return {
        "orders": rows,
        "income": income,
        "minutes": minutes,
        "hourly": hourly_rate(income, minutes),
        "missing": sum(1 for o in rows if o.income and not o.minutes),
    }


def monthly_income(user):
    day = localdate().replace(day=1)
    months = {}
    for offset in range(-5, 1):
        year, month = divmod(day.month - 1 + offset, 12)
        months[day.replace(year=day.year + year, month=month + 1)] = 0
    sums = (
        Payment.objects.filter(order__client__owner=user, date__gte=min(months))
        .order_by()
        .values(month=TruncMonth("date"))
        .annotate(total=Sum("rubles"))
    )
    for row in sums:
        if row["month"] in months:
            months[row["month"]] = row["total"]
    peak = max(months.values()) or 1
    return [
        (date, amount, round(amount * 100 / peak)) for date, amount in months.items()
    ]


def target_for(user):
    return RateGoal.objects.filter(user=user).values_list("hourly", flat=True).first()


def compare_rates(data, user):
    target = target_for(user)
    data["goal"] = target
    if target:
        for order in data["orders"]:
            order.delta = order.hourly - target if order.hourly is not None else None
        if data.get("hourly") is not None:
            data["delta"] = data["hourly"] - target
