from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from ledger import views

urlpatterns = [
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
    path("orders/", views.overview, {"full": True}, name="orders"),
    path("clients/", views.clients, name="clients"),
    path("clients/new/", views.client_edit, name="client_new"),
    path("clients/<int:pk>/", views.client_edit, name="client_edit"),
    path("orders/new/", views.order_edit, name="order_new"),
    path("orders/<int:pk>/edit/", views.order_edit, name="order_edit"),
    path("orders/<int:pk>/", views.detail, name="detail"),
    path(
        "orders/<int:pk>/payment/", views.add_entry, {"payment": True}, name="payment"
    ),
    path("orders/<int:pk>/time/", views.add_entry, name="time"),
    path("delete/<str:kind>/<int:pk>/", views.remove, name="remove"),
]
