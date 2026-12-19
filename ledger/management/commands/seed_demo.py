from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.timezone import localdate

from ledger.models import Client, Order, Payment, TimeEntry


class Command(BaseCommand):
    help = "Создаёт профиль только для просмотра с 12 заказами"

    @transaction.atomic
    def handle(self, *args, **options):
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
