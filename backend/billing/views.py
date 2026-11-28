from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.permissions import IsAdmin
from .models import InvoiceStatus, PricingSetting, SubscriptionInvoice
from .serializers import PricingSettingSerializer, SubscriptionInvoiceSerializer


@api_view(["GET"])
@permission_classes([AllowAny])
def pricing_public(request):
    """Public, unauthenticated: current price per outlet, for the live
    estimate shown on the /apply signup form before the owner has an
    account."""
    return Response(PricingSettingSerializer(PricingSetting.current()).data)


class SubscriptionInvoiceViewSet(viewsets.ReadOnlyModelViewSet):
    """Platform-admin only: view generated billing invoices and mark them
    paid once payment is received outside the app (bKash/bank transfer —
    no payment-gateway integration in v1)."""

    queryset = SubscriptionInvoice.objects.select_related("organization", "marked_paid_by")
    serializer_class = SubscriptionInvoiceSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        qs = super().get_queryset()
        status_param = self.request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)
        return qs

    @action(detail=True, methods=["post"], url_path="mark-paid")
    def mark_paid(self, request, pk=None):
        invoice = self.get_object()
        if invoice.status == InvoiceStatus.PAID:
            raise ValidationError("This invoice is already marked paid.")
        invoice.status = InvoiceStatus.PAID
        invoice.paid_at = timezone.now()
        invoice.marked_paid_by = request.user
        invoice.save(update_fields=["status", "paid_at", "marked_paid_by"])
        return Response(SubscriptionInvoiceSerializer(invoice).data)
