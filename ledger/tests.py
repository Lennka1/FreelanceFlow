from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import requests
from django.contrib.auth.models import User
from django.test import TestCase
from django.utils.timezone import localdate

from .models import Client, Order, Payment, TimeEntry
from .services import monthly_income, previous_fees, totals


class LedgerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("test_user")
        self.client.force_login(self.user)
        self.customer = Client.objects.create(owner=self.user, name="Анна")
        self.order = Order.objects.create(client=self.customer, title="Сайт")
        self.url = f"/orders/{self.order.pk}/"
        self.data = {
            "amount": "100",
            "currency": "USD",
            "date": localdate(),
            "platform": "direct",
            "fee_percent": "0",
        }

    @patch("ledger.services.requests.get")
    def test_platform_fee(self, get):
        get.return_value.content = b"<ValCurs><Valute><CharCode>USD</CharCode><Value>90</Value><Nominal>1</Nominal></Valute></ValCurs>"
        self.client.post(
            self.url + "payment/", dict(self.data, platform="patreon", fee_percent="10")
        )
        self.client.post(self.url + "time/", {"date": localdate(), "minutes": 180})
        self.assertEqual(totals(Order.objects.all())["hourly"], 2700)
        self.assertEqual(monthly_income(self.user)[-1][1], 8100)
        self.assertContains(self.client.get(self.url), "Patreon")
        self.assertContains(
            self.client.get(self.url + "payment/"), '"patreon": "10.00"'
        )
        other = User.objects.create_user("new_user")
        self.assertEqual(previous_fees(other), {})

    def test_invalid_fees(self):
        for fee in ("-1", "100.01", "", "0.001"):
            self.client.post(
                self.url + "payment/", dict(self.data, currency="RUB", fee_percent=fee)
            )
        self.assertFalse(Payment.objects.exists())

    def test_fee_rounding(self):
        self.client.post(
            self.url + "payment/",
            dict(
                self.data,
                amount="10.01",
                currency="RUB",
                platform="boosty",
                fee_percent="50",
            ),
        )
        self.assertEqual(Payment.objects.get().rubles, Decimal("5.01"))

    def test_partial_payments(self):
        for minutes in (30, 60, 30):
            self.client.post(
                self.url + "time/", {"minutes": minutes, "date": localdate()}
            )
        for amount in (1000, 2500):
            self.client.post(
                self.url + "payment/", dict(self.data, currency="RUB", amount=amount)
            )
        result = totals(Order.objects.all())
        self.assertEqual(result["hourly"], 1750)
        self.assertEqual(monthly_income(self.user)[-1][1], 3500)
        self.assertContains(self.client.get(self.url), "Сайт")

    @patch("ledger.services.requests.get")
    def test_currency(self, get):
        get.return_value.content = b"<ValCurs><Valute><CharCode>USD</CharCode><Value>905,1234</Value><Nominal>10</Nominal></Valute></ValCurs>"
        self.client.post(self.url + "payment/", self.data)
        self.assertEqual(Payment.objects.get().rubles, Decimal("9051.23"))
        self.assertIsNone(totals(Order.objects.all())["hourly"])
        self.client.get(self.url)
        get.assert_called_once()

    @patch("ledger.services.requests.get", side_effect=requests.Timeout)
    def test_timeout(self, get):
        self.assertContains(
            self.client.post(self.url + "payment/", self.data), "Не удалось"
        )
        self.assertFalse(Payment.objects.exists())

    def test_invalid_values(self):
        for n in (0, -1, 1441):
            self.client.post(self.url + "time/", {"minutes": n, "date": localdate()})
        self.client.post(
            self.url + "time/", {"minutes": 20, "date": localdate() + timedelta(days=1)}
        )
        self.client.post(self.url + "payment/", dict(self.data, amount=0))
        self.assertFalse(TimeEntry.objects.exists())
        self.assertFalse(Payment.objects.exists())

    def test_other_owner(self):
        other = User.objects.create_user("other")
        self.client.force_login(other)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url + "time/", {}).status_code, 404)
        self.client.post(f"/delete/order/{self.order.pk}/")
        Client.objects.create(owner=other, name="Бюро")
        self.client.post(
            "/orders/new/",
            {"title": "Test", "client": self.customer.pk, "status": "done"},
        )
        self.assertEqual(Order.objects.count(), 1)

    def test_demo_cannot_write(self):
        User.objects.create_user("showcase")
        self.client.post("/demo/")
        self.client.post("/clients/new/", {"name": "Новый"})
        self.assertEqual(Client.objects.count(), 1)

    def test_search_and_protection(self):
        self.assertContains(self.client.get("/orders/", {"q": "сАй"}), "Сайт")
        self.assertNotContains(self.client.get("/orders/", {"status": "done"}), "Сайт")
        self.assertContains(
            self.client.post(f"/delete/client/{self.customer.pk}/"), "есть заказы"
        )
