from functools import wraps

from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.db.models.deletion import ProtectedError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import ClientForm, OrderForm, PaymentForm, SearchForm, TimeForm
from .models import Client, Order, Payment, TimeEntry
from .services import monthly_income, totals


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
def overview(request, full=False):
    orders = owned(request.user)
    form = SearchForm(request.GET)
    if full and form.is_valid():
        status = form.cleaned_data["status"]
        if status:
            orders = orders.filter(status=status)
        # SQLite не учитывает регистр кириллицы в LIKE корректно.
        query = form.cleaned_data["q"].casefold()
        if query:
            ids = [
                o.pk
                for o in orders
                if query in o.title.casefold() or query in o.client.name.casefold()
            ]
            orders = orders.filter(pk__in=ids)
    data = totals(orders)
    if not full:
        data["chart"] = monthly_income(request.user)
        data["orders"] = data["orders"][:5]
    return render(request, "overview.html", dict(data, full=full, form=form))


@login_required
def clients(request):
    clients = (
        Client.objects.filter(owner=request.user)
        .annotate(count=Count("orders"))
        .order_by("name")
    )
    return render(request, "clients.html", {"clients": clients})


@writable
def client_edit(request, pk=None):
    client = (
        get_object_or_404(Client, owner=request.user, pk=pk)
        if pk
        else Client(owner=request.user)
    )
    form = ClientForm(request.POST or None, instance=client)
    if form.is_valid():
        form.save()
        return redirect("clients")
    return form_page(request, form, "Изменить клиента" if pk else "Новый клиент")


@writable
def order_edit(request, pk=None):
    if not Client.objects.filter(owner=request.user).exists() and not pk:
        return redirect("client_new")
    order = get_object_or_404(owned(request.user), pk=pk) if pk else None
    form = OrderForm(request.POST or None, instance=order, user=request.user)
    if form.is_valid():
        return redirect("detail", pk=form.save().pk)
    return form_page(request, form, "Изменить заказ" if pk else "Новый заказ")


@login_required
def detail(request, pk):
    data = totals(owned(request.user).filter(pk=pk))
    if not data["orders"]:
        raise Http404
    return render(request, "detail.html", dict(data, order=data["orders"][0]))


@writable
def add_entry(request, pk, payment=False):
    order = get_object_or_404(owned(request.user), pk=pk)
    data = request.POST if request.method == "POST" else None
    form = PaymentForm(data, user=request.user) if payment else TimeForm(data)
    if form.is_valid():
        form.instance.order = order
        try:
            if payment:
                form.prepare()
        except ValidationError as error:
            form.add_error(None, error)
        else:
            form.save()
            return redirect("detail", pk=pk)
    title = "Оплата" if payment else "Время"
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
            if kind in ("payment", "time"):
                return redirect("detail", pk=obj.order_id)
            return redirect("clients" if kind == "client" else "orders")
    return render(request, "remove.html", {"obj": obj, "kind": kind, "error": error})
