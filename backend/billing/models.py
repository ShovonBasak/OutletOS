from decimal import Decimal

from django.db import models


class PricingSetting(models.Model):
    """Singleton: the current price per active outlet per month. Used both to
    show a live estimate on the public /apply signup form and by
    generate_subscription_invoices to price each month's invoices.
    Admin-editable (Django admin) — changing it needs no deploy. A price
    change never rewrites past invoices: SubscriptionInvoice snapshots the
    rate it billed at, at generation time."""

    price_per_outlet_bdt = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1000.00"))
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Pricing setting"
        verbose_name_plural = "Pricing setting"

    def __str__(self):
        return f"৳{self.price_per_outlet_bdt} / outlet / month"

    @classmethod
    def current(cls):
        obj = cls.objects.order_by("id").first()
        if obj is None:
            obj = cls.objects.create()
        return obj


class InvoiceStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    PAID = "PAID", "Paid"


class SubscriptionInvoice(models.Model):
    """One row per organization per billing period (calendar month). Pricing
    is metered, not a committed quota: generate_subscription_invoices counts
    how many Outlet rows are currently active for the org and bills for
    that count. Deactivating an outlet needs no separate billing step — the
    next invoice simply counts fewer outlets; there is deliberately no
    manually-entered "my outlet count" field anywhere past signup.

    outlet_count and price_per_outlet are snapshotted at generation time so
    a later PricingSetting change, or an outlet being reactivated/deactivated
    after the fact, never rewrites a past invoice's numbers.

    Payment is collected manually (bKash/bank transfer) outside the app —
    an admin marks this PAID once received. No payment-gateway integration
    in v1, matching this project's "fully manual entry" philosophy
    elsewhere."""

    organization = models.ForeignKey(
        "catalog.Organization", on_delete=models.CASCADE, related_name="subscription_invoices",
    )
    period_start = models.DateField()
    period_end = models.DateField()
    outlet_count = models.PositiveIntegerField()
    price_per_outlet = models.DecimalField(max_digits=10, decimal_places=2)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=InvoiceStatus.choices, default=InvoiceStatus.PENDING)
    generated_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    marked_paid_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
    )

    class Meta:
        ordering = ["-period_start", "organization__name"]
        unique_together = ("organization", "period_start")

    def __str__(self):
        return f"{self.organization} — {self.period_start:%b %Y} (৳{self.amount}, {self.status})"
