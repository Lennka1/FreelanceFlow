from django.contrib import admin

from .models import Client, Order, Payment, RateGoal, TimeEntry


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "contact")
    search_fields = ("name", "owner__username")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("title", "client", "status")
    search_fields = ("title", "client__name")


@admin.register(TimeEntry)
class TimeAdmin(admin.ModelAdmin):
    list_display = ("order", "date", "minutes")
    search_fields = ("order__title", "order__client__name")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        "order",
        "date",
        "amount",
        "currency",
        "platform",
        "fee_percent",
        "rate",
        "rubles",
    )
    search_fields = ("order__title", "order__client__name")
    readonly_fields = list_display

    def has_add_permission(self, request):
        return False


@admin.register(RateGoal)
class RateGoalAdmin(admin.ModelAdmin):
    list_display = ("user", "hourly")
    search_fields = ("user__username",)
