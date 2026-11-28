from django.contrib import admin

from .models import PricingSetting, SubscriptionInvoice


@admin.register(PricingSetting)
class PricingSettingAdmin(admin.ModelAdmin):
    list_display = ["price_per_outlet_bdt", "updated_at"]

    def has_add_permission(self, request):
        # Singleton — edit the existing row, never add a second one.
        return not PricingSetting.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SubscriptionInvoice)
class SubscriptionInvoiceAdmin(admin.ModelAdmin):
    list_display = [
        "organization", "period_start", "outlet_count", "price_per_outlet",
        "amount", "status", "paid_at",
    ]
    list_filter = ["status", "period_start"]
    search_fields = ["organization__name"]
    readonly_fields = [
        "organization", "period_start", "period_end", "outlet_count",
        "price_per_outlet", "amount", "generated_at",
    ]
