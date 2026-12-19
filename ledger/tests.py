from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

import requests
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.utils.timezone import localdate

from .models import Client, Order, Payment, TimeEntry
from .services import monthly_income, previous_fees, totals


class LedgerTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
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

    def test_demo_currencies(self):
        call_command("seed_demo")
        call_command("seed_demo", "--currencies")
        demo = Order.objects.filter(client__owner__username="showcase")
        self.assertEqual(demo.count(), 12)
        order = demo.get(title="Обложка подкаста")
        self.assertCountEqual(
            order.payment_set.values_list("currency", flat=True), ["USD", "EUR"]
        )
        self.assertEqual(Payment.objects.filter(order__in=demo).count(), 13)
        self.assertFalse(self.order.payment_set.exists())

    def test_exact_client_and_pagination(self):
        other = Client.objects.create(owner=self.user, name="Анна Плюс")
        Order.objects.create(client=other, title="Чужой проект")
        for i in range(10):
            Order.objects.create(client=self.customer, title=f"Проект {i}")
        response = self.client.get("/orders/", {"client": self.customer.pk})
        self.assertNotContains(response, "Чужой проект")
        self.assertEqual(len(response.context["orders"]), 10)
        self.assertContains(response, "page=2")
        self.assertContains(
            self.client.get("/orders/", {"client": self.customer.pk, "page": 2}), "Сайт"
        )

    def test_first_order(self):
        self.client.force_login(User.objects.create_user("beginner"))
        self.assertRedirects(self.client.get("/orders/new/"), "/orders/first-client/")
        response = self.client.post(
            "/orders/first-client/", {"name": "Новый"}, follow=True
        )
        self.assertEqual(
            int(response.context["form"]["client"].value()),
            Client.objects.get(name="Новый").pk,
        )

    @patch("ledger.services.requests.get")
    def test_edit_preserves_rate(self, get):
        p = Payment.objects.create(
            order=self.order,
            date=localdate(),
            currency="USD",
            amount=100,
            rate=80,
            rubles=8000,
            platform="direct",
        )
        self.assertContains(self.client.get("/"), "без записей времени")
        self.client.post(self.url + f"payment/{p.pk}/", dict(self.data, amount=200))
        get.assert_not_called()
        p.refresh_from_db()
        self.assertEqual(p.rubles, 16000)
        t = TimeEntry.objects.create(order=self.order, minutes=60)
        self.client.post(
            self.url + f"time/{t.pk}/", {"date": localdate(), "minutes": 120}
        )
        self.assertEqual(self.client.get("/").context["hourly"], 8000)
        self.client.force_login(User.objects.create_user("stranger"))
        self.assertEqual(
            self.client.get(self.url + f"payment/{p.pk}/").status_code, 404
        )

    def test_report_period_and_net_income(self):
        today = localdate()
        previous = today.replace(day=1) - timedelta(days=1)
        for day in [today, previous]:
            self.client.post(
                self.url + "payment/",
                dict(self.data, date=day, currency="RUB", fee_percent=10),
            )
        self.client.post(self.url + "time/", {"minutes": 120, "date": today})
        month = self.client.get("/analytics/?period=1").context
        self.assertEqual(month["total"].gross, 100)
        self.assertEqual(month["total"].fees, 10)
        self.assertEqual(month["ranked"][0].hourly, 45)
        self.assertEqual(self.client.get("/analytics/").context["total"].net, 180)
        self.client.force_login(User.objects.create_user("empty"))
        self.assertContains(self.client.get("/analytics/"), "не было оплат")

    @patch("ledger.services.requests.get")
    def test_quote_rounds_up_and_does_not_save(self, get):
        get.return_value.content = b"<ValCurs><Valute><CharCode>USD</CharCode><Value>90</Value><Nominal>1</Nominal></Valute></ValCurs>"
        data = {
            "date": localdate(),
            "currency": "USD",
            "hours": "20",
            "hourly": "2000",
            "fee_percent": "10",
        }
        result = self.client.post("/calculator/", data).context["result"]
        self.assertEqual(result["price"], Decimal("493.83"))
        self.assertGreaterEqual(result["net"], 40000)
        self.assertIsNone(
            self.client.post("/calculator/", dict(data, fee_percent=100)).context[
                "result"
            ]
        )
        self.assertFalse(Payment.objects.exists())
        get.assert_called_once()

    @patch("ledger.services.requests.get", side_effect=requests.Timeout)
    def test_calculator_timeout(self, get):
        data = {
            "date": localdate(),
            "currency": "EUR",
            "hours": "2",
            "hourly": "200",
            "fee_percent": "1",
        }
        self.assertContains(self.client.post("/calculator/", data), "Не удалось")

    @patch("ledger.services.requests.get")
    def test_fallback_checks_date_and_caches(self, get):
        today = localdate()

        def daily(date):
            return Mock(
                content=f'<ValCurs Date="{date:%d.%m.%Y}"><Valute><CharCode>USD</CharCode><Value>80</Value><Nominal>1</Nominal></Valute></ValCurs>'.encode()
            )

        get.side_effect = [
            requests.Timeout,
            daily(today + timedelta(days=1)),
            daily(today),
        ]
        self.client.post(self.url + "payment/", self.data)
        self.client.post(self.url + "payment/", self.data)
        self.assertEqual(get.call_count, 3)
        self.assertEqual(Payment.objects.filter(rubles=8000).count(), 2)

    @patch("ledger.services.requests.get", side_effect=requests.Timeout)
    def test_old_payment_never_uses_current_feed(self, get):
        self.client.post(
            self.url + "payment/", dict(self.data, date=localdate() - timedelta(days=7))
        )
        get.assert_called_once()
        self.assertFalse(Payment.objects.exists())

    def test_goal_comparison_and_reset(self):
        self.client.post("/goal/", {"hourly": "1500"})
        self.client.post(
            self.url + "payment/", dict(self.data, currency="RUB", amount="1800")
        )
        self.client.post(self.url + "time/", {"date": localdate(), "minutes": 60})
        self.assertEqual(self.client.get("/").context["delta"], 300)
        self.assertEqual(
            self.client.get("/calculator/").context["form"]["hourly"].value(), 1500
        )
        self.client.post("/goal/", {"hourly": ""})
        self.assertIsNone(self.client.get("/").context["goal"])
