from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from django.db.models import Sum
from django.utils.timezone import localdate

from .models import Payment, TimeEntry
from .services import exchange_rate, hourly_rate, money, net_rubles


@dataclass
class Amounts:
    gross: Decimal = Decimal(0)
    net: Decimal = Decimal(0)

    @property
    def fees(self):
        return self.gross - self.net

    def add(self, payment):
        self.gross += money(payment.amount * payment.rate)
        self.net += payment.rubles


@dataclass
class ClientResult:
    client: object
    income: Decimal = Decimal(0)
    minutes: int = 0
    missing: bool = False

    @property
    def hourly(self):
        return hourly_rate(self.income, self.minutes)


def period_start(months):
    today = localdate()
    year, month = divmod(today.month - months, 12)
    return today.replace(year=today.year + year, month=month + 1, day=1)


def report(orders, months):
    payments = Payment.objects.filter(order__in=orders).order_by()
    times = TimeEntry.objects.filter(order__in=orders).order_by()
    start = period_start(months) if months else None
    if start:
        payments = payments.filter(date__gte=start)
        times = times.filter(date__gte=start)
    minutes = dict(times.values_list("order_id").annotate(total=Sum("minutes")))
    total = Amounts()
    platforms = {}
    incomes = {}
    for payment in payments.iterator():
        total.add(payment)
        platforms.setdefault(payment.get_platform_display(), Amounts()).add(payment)
        incomes[payment.order_id] = incomes.get(payment.order_id, 0) + payment.rubles

    clients = {}
    for order in orders.filter(pk__in=incomes.keys() | minutes.keys()):
        row = clients.setdefault(order.client_id, ClientResult(order.client))
        row.income += incomes.get(order.pk, 0)
        row.minutes += minutes.get(order.pk, 0)
        if order.pk in incomes and order.pk not in minutes:
            row.missing = True
    ranked = sorted(
        clients.values(),
        key=lambda row: row.hourly if row.hourly is not None else -1,
        reverse=True,
    )
    return {"total": total, "platforms": platforms, "ranked": ranked, "start": start}


def quote(hourly, hours, fee_percent, currency, date):
    rate = exchange_rate(currency, date)
    target = hourly * hours
    price = (target * 100 / (rate * (100 - fee_percent))).quantize(
        Decimal("0.01"), rounding=ROUND_CEILING
    )
    net = net_rubles(price, rate, fee_percent)
    return {
        "price": price,
        "net": net,
        "fees": money(price * rate) - net,
        "currency": currency,
        "date": date,
        "rate": rate,
        "target": money(target),
    }
