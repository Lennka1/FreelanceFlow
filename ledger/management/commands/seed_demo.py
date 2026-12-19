from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.timezone import localdate

from ledger.models import Client, Order, Payment, TimeEntry
from ledger.services import net_rubles


class Command(BaseCommand):
    help = "Создаёт профиль только для просмотра с 12 заказами"

    def add_arguments(self, parser):
        parser.add_argument(
            "--fees",
            action="store_true",
            help="Обновить пример комиссии в старой демобазе",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["fees"]:
            demo = User.objects.get(username="showcase")
            if demo.has_usable_password() or demo.is_staff:
                raise CommandError("Это не демонстрационный профиль")
            self.add_fee_example(demo)
            return
        if User.objects.filter(username="showcase").exists():
            raise CommandError("Профиль showcase уже существует")
        user = User.objects.create_user("showcase")
        clients = [
            Client.objects.create(owner=user, name=name)
            for name in ("Студия Маяк", "Кофейня Зерно", "Анна Белова", "Бюро Север")
        ]
        titles = [
            "Афиша фестиваля",
            "Меню кофейни",
            "Портфолио",
            "Сайт бюро",
            "Плакат",
            "Карточки товаров",
            "Обработка фото",
            "Каталог мебели",
            "Фирменный стиль",
            "Сайт кофейни",
            "Обложка подкаста",
            "Бот для заявок",
        ]
        today = localdate()
        for i, title in enumerate(titles):
            year, month = divmod(today.month - 6 + i // 2, 12)
            day = today.replace(year=today.year + year, month=month + 1, day=1)
            order = Order.objects.create(
                client=clients[i % 4],
                title=title,
                status="active" if i in (9, 11) else "done",
            )
            TimeEntry.objects.create(
                order=order, date=day, minutes=60 * (3 + i % 7) + 30
            )
            amount = [
                6000,
                9500,
                18000,
                14000,
                7500,
                13000,
                8500,
                32000,
                17000,
                16000,
                6000,
                19000,
            ][i]
            Payment.objects.create(
                order=order,
                date=day,
                amount=amount,
                currency="RUB",
                rate=1,
                rubles=amount,
            )
        self.add_fee_example(user)

    @staticmethod
    def add_fee_example(user):
        # Условная комиссия для демонстрации, итог и ставка остаются прежними.
        payments = Payment.objects.filter(
            order__client__owner=user,
            platform="unknown",
            currency="RUB",
            rate=1,
            fee_percent=0,
        )
        payments.filter(
            order__title="Бот для заявок", amount=19000, rubles=19000
        ).update(
            platform="boosty",
            amount=20000,
            fee_percent=5,
            rubles=net_rubles(20000, 1, Decimal(5)),
        )
        payments.update(platform="direct")
