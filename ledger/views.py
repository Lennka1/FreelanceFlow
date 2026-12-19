from functools import wraps

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count
from django.db.models.deletion import ProtectedError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import (
    ClientForm,
    GoalForm,
    OrderForm,
    PaymentForm,
    PeriodForm,
    QuoteForm,
    SearchForm,
    TimeForm,
)
from .models import Client, Order, Payment, RateGoal, TimeEntry
from .reports import quote, report
from .services import (
    compare_rates,
    filter_orders,
    monthly_income,
    summary,
    target_for,
    totals,
)


@require_POST
def demo(request):
    user = get_object_or_404(
        User, username="showcase", is_staff=False, is_superuser=False, is_active=True
    )
    if user.has_usable_password():
        raise Http404
    login(request, user)
    return redirect("home")


def writable(view):
    @wraps(view)
    @login_required
    def check(request, *args, **kwargs):
        if request.user.username == "showcase":
            return redirect("home")
        return view(request, *args, **kwargs)

    return check


def owned(user):
    return (
        Order.objects.filter(client__owner=user)
        .select_related("client")
        .order_by("-pk")
    )


def form_page(request, form, title, submit="Сохранить"):
    return render(
        request, "form.html", {"form": form, "title": title, "submit": submit}
    )


def signup(request):
    form = UserCreationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        return redirect("home")
    return form_page(request, form, "Регистрация", "Создать аккаунт")


@login_required
def overview(request):
    orders = owned(request.user)
    data = summary(orders)
    data["orders"] = totals(orders[:5])["orders"]
    data["chart"] = monthly_income(request.user)
    compare_rates(data, request.user)
    return render(request, "overview.html", data)


@login_required
def order_list(request):
    orders = owned(request.user)
    form = SearchForm(request.GET, user=request.user)
    if form.is_valid():
        orders = filter_orders(orders, form.cleaned_data)
    else:
        orders = orders.none()
    page = Paginator(orders, 10).get_page(request.GET.get("page"))
    data = totals(page.object_list)
    compare_rates(data, request.user)
    return render(request, "overview.html", dict(data, full=True, form=form, page=page))


@login_required
def clients(request):
    clients = (
        Client.objects.filter(owner=request.user)
        .annotate(count=Count("orders"))
        .order_by("name")
    )
    return render(request, "clients.html", {"clients": clients})


@writable
def client_edit(request, pk=None, first=False):
    client = (
        get_object_or_404(Client, owner=request.user, pk=pk)
        if pk
        else Client(owner=request.user)
    )
    form = ClientForm(request.POST or None, instance=client)
    if form.is_valid():
        client = form.save()
        messages.success(request, "Клиент сохранён")
        if first:
            return redirect("order_for", client_id=client.pk)
        return redirect("clients")
    return form_page(request, form, "Изменить клиента" if pk else "Новый клиент")


@writable
def order_edit(request, pk=None, client_id=None):
    if not Client.objects.filter(owner=request.user).exists() and not pk:
        return redirect("first_client")
    order = get_object_or_404(owned(request.user), pk=pk) if pk else None
    form = OrderForm(
        request.POST or None,
        instance=order,
        user=request.user,
        initial={"client": get_object_or_404(Client, owner=request.user, pk=client_id)}
        if client_id
        else {},
    )
    if form.is_valid():
        messages.success(request, "Заказ сохранён")
        return redirect("detail", pk=form.save().pk)
    return form_page(request, form, "Изменить заказ" if pk else "Новый заказ")


@login_required
def detail(request, pk):
    data = totals(owned(request.user).filter(pk=pk))
    if not data["orders"]:
        raise Http404
    compare_rates(data, request.user)
    return render(request, "detail.html", dict(data, order=data["orders"][0]))


@writable
def edit_entry(request, pk, payment=False, entry_id=None):
    order = get_object_or_404(owned(request.user), pk=pk)
    data = request.POST if request.method == "POST" else None
    model = Payment if payment else TimeEntry
    entry = (
        get_object_or_404(model, order=order, pk=entry_id)
        if entry_id
        else model(order=order)
    )
    form = (
        PaymentForm(data, user=request.user, instance=entry)
        if payment
        else TimeForm(data, instance=entry)
    )
    if form.is_valid():
        try:
            if payment:
                form.prepare()
        except ValidationError as error:
            form.add_error(None, error)
        else:
            form.save()
            messages.success(request, "Запись сохранена")
            return redirect("detail", pk=pk)
    title = "Оплата" if payment else "Время"
    if entry_id:
        title = "Изменить · " + title
    return form_page(request, form, f"{title} · {order.title}")


@writable
def remove(request, kind, pk):
    orders = owned(request.user)
    sources = {
        "order": orders,
        "client": Client.objects.filter(owner=request.user),
        "payment": Payment.objects.filter(order__in=orders),
        "time": TimeEntry.objects.filter(order__in=orders),
    }
    if kind not in sources:
        raise Http404
    obj = get_object_or_404(sources[kind], pk=pk)
    error = None
    if request.method == "POST":
        try:
            obj.delete()
        except ProtectedError:
            error = "У клиента есть заказы. Сначала перенесите их другому клиенту или удалите."
        else:
            messages.success(request, "Запись удалена")
            if kind in ("payment", "time"):
                return redirect("detail", pk=obj.order_id)
            return redirect("clients" if kind == "client" else "orders")
    return render(request, "remove.html", {"obj": obj, "kind": kind, "error": error})


@login_required
def analytics(request):
    form = PeriodForm(request.GET or {"period": "0"})
    months = form.cleaned_data["period"] if form.is_valid() else 0
    return render(
        request, "analytics.html", dict(report(owned(request.user), months), form=form)
    )


@login_required
def calculator(request):
    form = QuoteForm(
        request.POST if request.method == "POST" else None,
        initial={"hourly": target_for(request.user) or 2000},
    )
    result = None
    if form.is_valid():
        try:
            result = quote(**form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
    return render(request, "calculator.html", {"form": form, "result": result})


@writable
def goal(request):
    form = GoalForm(
        request.POST if request.method == "POST" else None,
        initial={"hourly": target_for(request.user)},
    )
    if form.is_valid():
        hourly = form.cleaned_data["hourly"]
        if hourly is None:
            RateGoal.objects.filter(user=request.user).delete()
        else:
            RateGoal.objects.update_or_create(
                user=request.user, defaults={"hourly": hourly}
            )
        messages.success(request, "Настройки ставки сохранены")
        return redirect("home")
    return form_page(request, form, "Желаемая ставка")
