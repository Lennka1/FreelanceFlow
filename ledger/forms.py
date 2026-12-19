from django import forms
from django.utils.timezone import localdate

from .models import Client, Order, Payment, TimeEntry
from .services import exchange_rate, money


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
        )

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Введите сумму больше нуля.")
        return amount

    def prepare(self):
        payment = self.instance
        payment.rate = exchange_rate(payment.currency, payment.date)
        payment.rubles = money(payment.amount * payment.rate)
