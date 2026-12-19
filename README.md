# FreelanceFlow

[Открыть сайт](https://lennyda.pythonanywhere.com/) · [Техническое задание](TZ.md) · [Разбор расчётов](GUIDE.md)

Сервис показывает, сколько приносит час работы над каждым заказом. У одного заказа может быть несколько платежей. Например, заказчик перевёл аванс в долларах, а остаток заплатил в рублях. Программа переводит каждую оплату в рубли по курсу на дату поступления и делит общий доход на затраченное время.

На странице входа нажмите «Открыть демо с заказами». Там 12 заказов для просмотра. Чтобы попробовать свой пример, зарегистрируйтесь, добавьте клиента, создайте заказ и в его карточке укажите время и оплату.

![Обзор доходов и заказов](overview.jpg)

## Как запустить

Проект проверен на Python 3.12 и Django 5.2. База SQLite создаётся при миграции. WhiteNoise раздаёт статику, Waitress запускает локальный сервер. Для валютных платежей нужен доступ к [XML Банка России](https://www.cbr.ru/development/SXML/). Запрос выполняет requests, ответ разбирает defusedxml.

В Windows откройте PowerShell в папке с manage.py и выполните команды для новой копии проекта.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\start.cmd
```

Если окружение и демо уже созданы, достаточно запустить start.cmd. Откроется http://127.0.0.1:8000/ . Оставьте окно сервера открытым до конца работы. Остановить его можно сочетанием Ctrl+C.

Для Linux и macOS из корня проекта с установленным Python 3.12 выполните

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py seed_demo
waitress-serve --listen=127.0.0.1:8000 config.wsgi:application
```

Команда seed_demo нужна один раз на пустой базе. Она создаёт пользователя showcase без пароля. Изменять данные в этом профиле через сайт нельзя.

## Проверка и администрирование

В активированном окружении запустите `python manage.py test`. В Windows без активации используйте `.\.venv\Scripts\python.exe manage.py test`. Тесты работают на временной базе.

Для доступа к /admin/ создайте администратора командой `python manage.py createsuperuser`. Платежи добавляются через карточку заказа, чтобы при сохранении учитывался курс.

![Заказ с оплатой и временем](order.jpg)

[Как выглядит обзор на телефоне](mobile.jpg)

## PythonAnywhere

Загрузите архив с папкой FreelanceFlow в домашний каталог нового аккаунта, распакуйте и выполните `bash ~/FreelanceFlow/deploy.sh` в Bash. Скрипт рассчитан на первое развёртывание. При обновлении сохраните базу и .secret, обновите зависимости, примените миграции и выполните collectstatic без повторного seed_demo.

В разделе Web выберите Manual configuration, Python 3.12 и окружение /home/USERNAME/flowenv. В WSGI-файле замените USERNAME на имя аккаунта с учётом регистра, а DOMAIN на выданное доменное имя без https://.

```python
import os
import sys

sys.path.insert(0, "/home/USERNAME/FreelanceFlow")
os.environ["ALLOWED_HOSTS"] = "DOMAIN"
os.environ["HTTPS"] = "1"
from config.wsgi import application
```

Включите Force HTTPS и нажмите Reload. DEBUG отключён. Ключ Django читается из переменной SECRET_KEY или создаётся при первом запуске в закрытом от веб-доступа файле .secret. В Git он не попадает. Сайт не принимает загрузки медиафайлов.
