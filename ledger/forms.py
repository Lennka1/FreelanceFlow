from decimal import Decimal
from typing import ClassVar

from django import forms
from django.utils.timezone import localdate

from .models import Client, Order, Payment, TimeEntry
from .services import exchange_rate, net_rubles, previous_fees


class ClientForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = (
            "name",
            "contact",
        )

    def clean_name(self):
        name = self.cleaned_data["name"]
        if (
            Client.objects.filter(owner=self.instance.owner, name=name)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise forms.ValidationError("Такой клиент уже есть.")
        return name


class OrderForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = (
            "title",
            "client",
            "status",
        )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["client"].queryset = Client.objects.filter(owner=user)


class SearchForm(forms.Form):
    client = forms.ModelChoiceField(
        queryset=Client.objects.none(),
        required=False,
        empty_label="Все клиенты",
        label="Клиент",
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["client"].queryset = Client.objects.filter(owner=user)

    q = forms.CharField(
        required=False,
        label="Поиск",
        widget=forms.TextInput(attrs={"placeholder": "Название заказа или клиент"}),
    )
    status = forms.ChoiceField(
        required=False,
        label="Статус",
        choices=[("", "Все статусы"), *Order.Status.choices],
    )


class EntryForm(forms.ModelForm):
    date = forms.DateField(
        label="Дата",
        initial=localdate,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )


class TimeForm(EntryForm):
    class Meta:
        model = TimeEntry
        fields = (
            "date",
            "minutes",
        )


class PaymentForm(EntryForm):
    class Meta:
        model = Payment
        fields = (
            "date",
            "amount",
            "currency",
            "platform",
            "fee_percent",
        )
        help_texts: ClassVar = {
            "fee_percent": "Укажите процент из отчёта. Если сумма уже после удержаний, введите 0."
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["platform"].choices = [("", "Выберите источник")] + [
            pair
            for pair in Payment.Platform.choices
            if pair[0] != Payment.Platform.UNKNOWN
        ]
        if not self.instance.pk:
            self.initial["platform"] = ""
        elif self.instance.platform == Payment.Platform.UNKNOWN:
            self.fields["platform"].choices = Payment.Platform.choices
        self.fees = previous_fees(user)

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Введите сумму больше нуля.")
        return amount

    def prepare(self):
        payment = self.instance
        if not payment.pk or {"currency", "date"}.intersection(self.changed_data):
            payment.rate = exchange_rate(payment.currency, payment.date)
        payment.rubles = net_rubles(payment.amount, payment.rate, payment.fee_percent)


class PeriodForm(forms.Form):
    period = forms.TypedChoiceField(
        label="Период",
        choices=[
            (0, "Всё время"),
            (1, "Текущий месяц"),
            (3, "3 месяца"),
            (6, "6 месяцев"),
        ],
        coerce=int,
        initial=0,
        widget=forms.Select(attrs={"aria-label": "Период"}),
    )


class QuoteForm(forms.Form):
    hourly = forms.DecimalField(
        label="Желаемая ставка, ₽/ч",
        min_value=Decimal("0.01"),
        decimal_places=2,
        max_digits=9,
        initial=2000,
    )
    hours = forms.DecimalField(
        label="Часы работы",
        min_value=Decimal("0.01"),
        decimal_places=2,
        max_digits=6,
        initial=20,
    )
    currency = forms.ChoiceField(
        label="Валюта счёта", choices=Payment._meta.get_field("currency").choices
    )
    fee_percent = forms.DecimalField(
        label="Комиссия, %",
        min_value=Decimal(0),
        max_value=Decimal("99.99"),
        decimal_places=2,
        initial=0,
    )
    date = forms.DateField(
        label="Дата курса",
        initial=localdate,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )

    def clean_date(self):
        day = self.cleaned_data["date"]
        if day > localdate():
            raise forms.ValidationError("Укажите сегодняшнюю или прошедшую дату.")
        return day


class GoalForm(forms.Form):
    hourly = forms.DecimalField(
        label="Цель, ₽/ч",
        max_digits=9,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        help_text="Оставьте поле пустым, чтобы отключить сравнение.",
    )
