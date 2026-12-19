from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from ledger import views

urlpatterns = [
    path("analytics/", views.analytics, name="analytics"),
    path("calculator/", views.calculator, name="calculator"),
    path("goal/", views.goal, name="goal"),
    path("demo/", views.demo, name="demo"),
    path("admin/", admin.site.urls),
    path(
        "login/",
        LoginView.as_view(
            template_name="form.html",
            extra_context={"title": "Вход", "submit": "Войти"},
        ),
        name="login",
    ),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("signup/", views.signup, name="signup"),
    path("", views.overview, name="home"),
    path("orders/", views.order_list, name="orders"),
    path(
        "orders/first-client/", views.client_edit, {"first": True}, name="first_client"
    ),
    path("orders/new/<int:client_id>/", views.order_edit, name="order_for"),
    path(
        "orders/<int:pk>/payment/<int:entry_id>/",
        views.edit_entry,
        {"payment": True},
        name="payment_edit",
    ),
    path("orders/<int:pk>/time/<int:entry_id>/", views.edit_entry, name="time_edit"),
    path("clients/", views.clients, name="clients"),
    path("clients/new/", views.client_edit, name="client_new"),
    path("clients/<int:pk>/", views.client_edit, name="client_edit"),
    path("orders/new/", views.order_edit, name="order_new"),
    path("orders/<int:pk>/edit/", views.order_edit, name="order_edit"),
    path("orders/<int:pk>/", views.detail, name="detail"),
    path(
        "orders/<int:pk>/payment/", views.edit_entry, {"payment": True}, name="payment"
    ),
    path("orders/<int:pk>/time/", views.edit_entry, name="time"),
    path("delete/<str:kind>/<int:pk>/", views.remove, name="remove"),
]
