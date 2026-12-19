from typing import ClassVar

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.timezone import localdate


class Client(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField("Имя или компания", max_length=100)
    contact = models.CharField("Контакт", max_length=120, blank=True)

    class Meta:
        ordering: ClassVar = ["name"]
        constraints = (
            models.UniqueConstraint(fields=["owner", "name"], name="unique_client"),
        )

    def __str__(self):
        return self.name


class Order(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "В работе"
        DONE = "done", "Сдан"
        CANCELLED = "cancelled", "Отменён"

    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="orders")
    title = models.CharField("Название заказа", max_length=140)
    status = models.CharField(
        "Статус", max_length=10, choices=Status, default=Status.ACTIVE
    )

    def __str__(self):
        return self.title


class Entry(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE)
    date = models.DateField(
        "Дата", default=localdate, validators=[MaxValueValidator(localdate)]
    )

    class Meta:
        abstract = True
        ordering: ClassVar = ["-date", "-pk"]


class TimeEntry(Entry):
    minutes = models.PositiveSmallIntegerField(
        "Минуты", validators=[MinValueValidator(1), MaxValueValidator(1440)]
    )

    class Meta(Entry.Meta):
        constraints = (
            models.CheckConstraint(
                condition=models.Q(minutes__range=(1, 1440)), name="valid_minutes"
            ),
        )


class Payment(Entry):
    class Platform(models.TextChoices):
        UNKNOWN = "unknown", "Источник не указан"
        DIRECT = "direct", "Прямой перевод"
        PATREON = "patreon", "Patreon"
        BOOSTY = "boosty", "Boosty"
        OTHER = "other", "Другое"

    platform = models.CharField(
        "Источник оплаты", max_length=10, choices=Platform, default=Platform.UNKNOWN
    )
    fee_percent = models.DecimalField(
        "Комиссия, %",
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    amount = models.DecimalField("Сумма до комиссии", max_digits=12, decimal_places=2)
    currency = models.CharField(
        "Валюта", max_length=3, choices=[(c, c) for c in ("RUB", "USD", "EUR")]
    )
    rate = models.DecimalField(max_digits=15, decimal_places=8, editable=False)
    rubles = models.DecimalField(max_digits=19, decimal_places=2, editable=False)

    class Meta(Entry.Meta):
        constraints = (
            models.CheckConstraint(
                condition=models.Q(fee_percent__range=(0, 100)), name="valid_fee"
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0, rate__gt=0), name="positive_payment"
            ),
        )


class RateGoal(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    hourly = models.DecimalField("Цель, ₽/ч", max_digits=9, decimal_places=2)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(hourly__gt=0), name="positive_goal"
            ),
        )

    def __str__(self):
        return f"{self.user} · {self.hourly} ₽/ч"
