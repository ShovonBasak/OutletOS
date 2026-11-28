"""Tests for metered outlet-count billing: generate_subscription_invoices
and the admin-facing SubscriptionInvoiceViewSet.

Run with: python manage.py test billing
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient, APITestCase

from billing.models import InvoiceStatus, PricingSetting, SubscriptionInvoice
from catalog.models import Organization, Outlet

User = get_user_model()


class GenerateSubscriptionInvoicesTests(TestCase):
    def setUp(self):
        PricingSetting.objects.create(price_per_outlet_bdt=Decimal("1000.00"))
        self.org = Organization.objects.create(name="Golden Bucket", slug="golden-bucket-billing")

    def test_bills_for_active_outlet_count(self):
        Outlet.objects.create(organization=self.org, name="Outlet 1")
        Outlet.objects.create(organization=self.org, name="Outlet 2")
        Outlet.objects.create(organization=self.org, name="Outlet 3", is_active=False)

        call_command("generate_subscription_invoices", "--period", "2026-11")

        invoice = SubscriptionInvoice.objects.get(organization=self.org)
        self.assertEqual(invoice.outlet_count, 2)
        self.assertEqual(invoice.amount, Decimal("2000.00"))
        self.assertEqual(invoice.status, InvoiceStatus.PENDING)

    def test_org_with_no_active_outlets_is_skipped(self):
        call_command("generate_subscription_invoices", "--period", "2026-11")
        self.assertFalse(SubscriptionInvoice.objects.filter(organization=self.org).exists())

    def test_deactivating_an_outlet_lowers_the_next_invoice_automatically(self):
        """The core behavior this whole feature is designed around: no field
        anywhere needs to be manually updated when an outlet is turned off —
        the next period's invoice just counts fewer active outlets."""
        o1 = Outlet.objects.create(organization=self.org, name="Outlet 1")
        Outlet.objects.create(organization=self.org, name="Outlet 2")

        call_command("generate_subscription_invoices", "--period", "2026-11")
        nov_invoice = SubscriptionInvoice.objects.get(organization=self.org, period_start="2026-11-01")
        self.assertEqual(nov_invoice.outlet_count, 2)

        o1.is_active = False
        o1.save(update_fields=["is_active"])

        call_command("generate_subscription_invoices", "--period", "2026-12")
        dec_invoice = SubscriptionInvoice.objects.get(organization=self.org, period_start="2026-12-01")
        self.assertEqual(dec_invoice.outlet_count, 1)
        self.assertEqual(dec_invoice.amount, Decimal("1000.00"))
        # The already-generated prior invoice is untouched.
        nov_invoice.refresh_from_db()
        self.assertEqual(nov_invoice.outlet_count, 2)

    def test_rerunning_same_period_is_idempotent(self):
        Outlet.objects.create(organization=self.org, name="Outlet 1")
        call_command("generate_subscription_invoices", "--period", "2026-11")
        call_command("generate_subscription_invoices", "--period", "2026-11")
        self.assertEqual(
            SubscriptionInvoice.objects.filter(organization=self.org, period_start="2026-11-01").count(), 1,
        )

    def test_price_change_does_not_rewrite_past_invoices(self):
        Outlet.objects.create(organization=self.org, name="Outlet 1")
        call_command("generate_subscription_invoices", "--period", "2026-11")

        setting = PricingSetting.current()
        setting.price_per_outlet_bdt = Decimal("2000.00")
        setting.save()

        invoice = SubscriptionInvoice.objects.get(organization=self.org, period_start="2026-11-01")
        self.assertEqual(invoice.price_per_outlet, Decimal("1000.00"))

    def test_channel_template_org_is_never_billed(self):
        template_org = Organization.objects.create(
            name="CP Five Star Template", slug="cp-five-star-billing-template", is_channel_template=True,
        )
        Outlet.objects.create(organization=template_org, name="Template Outlet")
        call_command("generate_subscription_invoices", "--period", "2026-11")
        self.assertFalse(SubscriptionInvoice.objects.filter(organization=template_org).exists())


class SubscriptionInvoiceViewSetTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(phone="01799999950", password="x", name="Admin")
        self.owner_org = Organization.objects.create(name="Golden Bucket", slug="golden-bucket-view")
        self.owner = User.objects.create_user(
            phone="01799999951", password="x", name="Owner", role="OWNER", organization=self.owner_org,
        )
        Outlet.objects.create(organization=self.owner_org, name="Outlet 1")
        call_command("generate_subscription_invoices", "--period", "2026-11")
        self.invoice = SubscriptionInvoice.objects.get(organization=self.owner_org)

        self.admin_client = APIClient()
        self.admin_client.force_authenticate(user=self.admin)
        self.owner_client = APIClient()
        self.owner_client.force_authenticate(user=self.owner)

    def test_owner_cannot_list_invoices(self):
        resp = self.owner_client.get("/api/subscription-invoices/")
        self.assertEqual(resp.status_code, 403)

    def test_admin_can_list_and_filter_by_status(self):
        resp = self.admin_client.get("/api/subscription-invoices/?status=PENDING")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(len(resp.data["results"]), 1)

    def test_admin_can_mark_paid(self):
        resp = self.admin_client.post(f"/api/subscription-invoices/{self.invoice.id}/mark-paid/")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, InvoiceStatus.PAID)
        self.assertEqual(self.invoice.marked_paid_by, self.admin)
        self.assertIsNotNone(self.invoice.paid_at)

    def test_double_mark_paid_rejected(self):
        self.admin_client.post(f"/api/subscription-invoices/{self.invoice.id}/mark-paid/")
        resp = self.admin_client.post(f"/api/subscription-invoices/{self.invoice.id}/mark-paid/")
        self.assertEqual(resp.status_code, 400)


class PricingPublicEndpointTests(APITestCase):
    def test_pricing_is_publicly_readable(self):
        PricingSetting.objects.create(price_per_outlet_bdt=Decimal("1500.00"))
        resp = APIClient().get("/api/billing/pricing/")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data["price_per_outlet_bdt"], "1500.00")
