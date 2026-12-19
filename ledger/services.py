from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import requests
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import ParseError, fromstring
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.utils.timezone import localdate

from .models import Payment


def exchange_rate(currency, day):
    if currency == "RUB":
        return Decimal(1)
    try:
        response = requests.get(
            "https://www.cbr.ru/scripts/XML_daily.asp",
            params={"date_req": day.strftime("%d/%m/%Y")},
            timeout=5,
        )
        response.raise_for_status()
        root = fromstring(response.content)
        for row in root.findall("Valute"):
            if row.findtext("CharCode") == currency:
                value = Decimal(row.findtext("Value", "").replace(",", "."))
                nominal = int(row.findtext("Nominal", "0"))
                if nominal > 0 and value.is_finite() and value > 0:
                    return value / nominal
    except (
        requests.RequestException,
        ParseError,
        DefusedXmlException,
        InvalidOperation,
        ValueError,
    ) as error:
        raise ValidationError(
            "Не удалось получить курс ЦБ. Повторите попытку позже."
        ) from error
    raise ValidationError("На эту дату нет курса выбранной валюты.")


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


def totals(orders):
    # Две отдельные выборки, иначе при JOIN каждый платёж повторится для каждой записи времени.
    rows = list(orders.prefetch_related("payment_set", "timeentry_set"))
    income = Decimal(0)
    minutes = 0
    for order in rows:
        order.income = sum((p.rubles for p in order.payment_set.all()), Decimal(0))
        order.minutes = sum(t.minutes for t in order.timeentry_set.all())
        order.hourly = (
            money(order.income * 60 / order.minutes) if order.minutes else None
        )
        income += order.income
        minutes += order.minutes
    return {
        "orders": rows,
        "income": income,
        "minutes": minutes,
        "hourly": money(income * 60 / minutes) if minutes else None,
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
