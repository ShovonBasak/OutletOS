from rest_framework import serializers

from .models import PricingSetting, SubscriptionInvoice


class PricingSettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = PricingSetting
        fields = ["price_per_outlet_bdt"]


class SubscriptionInvoiceSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    marked_paid_by_name = serializers.CharField(source="marked_paid_by.name", read_only=True, default=None)

    class Meta:
        model = SubscriptionInvoice
        fields = [
            "id", "organization", "organization_name", "period_start", "period_end",
            "outlet_count", "price_per_outlet", "amount", "status",
            "generated_at", "paid_at", "marked_paid_by", "marked_paid_by_name",
        ]
        read_only_fields = fields
