"""Tests for the shared-vs-outlet-specific FinancialAccount visibility rule:
outlet=None means shared across every outlet in the org; outlet=<id> means
visible only there (plus shared accounts). See
FinancialAccountViewSet.get_queryset.

Run with: python manage.py test finance.tests.test_outlet_scoped_accounts
"""
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from catalog.models import Organization, Outlet
from finance.models import AccountType, FinancialAccount

User = get_user_model()


def _mk_account(org, outlet, name, account_type=AccountType.BANK):
    return FinancialAccount.objects.create(
        organization=org, outlet=outlet, account_type=account_type,
        name=name, opening_balance=0, opening_balance_date="2026-01-01",
    )


class SingleOutletOrgUnaffectedTests(APITestCase):
    """The whole point: a single-outlet org (every real tenant today) must
    see exactly the same accounts as before this feature existed."""

    def setUp(self):
        self.org = Organization.objects.create(name="Golden Bucket", slug="golden-bucket-single-outlet")
        self.outlet = Outlet.objects.create(organization=self.org, name="Main")
        self.owner = User.objects.create_user(
            phone="01788877701", password="x", name="Owner", role="OWNER", organization=self.org,
        )
        self.staff = User.objects.create_user(
            phone="01788877702", password="x", name="Staff", role="STAFF",
            outlet=self.outlet, organization=self.org,
        )
        _mk_account(self.org, self.outlet, "Shop Cash", AccountType.CASH)
        _mk_account(self.org, self.outlet, "DBBL Bank")
        _mk_account(self.org, None, "Legacy Unscoped Account")

    def test_owner_sees_every_account_with_no_outlet_param(self):
        client = APIClient()
        client.force_authenticate(user=self.owner)
        resp = client.get("/api/financial-accounts/")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(len(resp.data["results"]), 3)

    def test_staff_sees_every_account_with_no_outlet_param(self):
        client = APIClient()
        client.force_authenticate(user=self.staff)
        resp = client.get("/api/financial-accounts/")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(len(resp.data["results"]), 3)


class MultiOutletOrgScopingTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Golden Bucket Multi", slug="golden-bucket-multi-outlet")
        self.outlet_a = Outlet.objects.create(organization=self.org, name="Outlet A")
        self.outlet_b = Outlet.objects.create(organization=self.org, name="Outlet B")
        self.owner = User.objects.create_user(
            phone="01788877703", password="x", name="Owner", role="OWNER", organization=self.org,
        )
        self.staff_a = User.objects.create_user(
            phone="01788877704", password="x", name="Staff A", role="STAFF",
            outlet=self.outlet_a, organization=self.org,
        )
        self.shared = _mk_account(self.org, None, "Shared DBBL Bank")
        self.a_only = _mk_account(self.org, self.outlet_a, "Outlet A Mobile Wallet", AccountType.MOBILE_WALLET)
        self.b_only = _mk_account(self.org, self.outlet_b, "Outlet B Mobile Wallet", AccountType.MOBILE_WALLET)

    def test_owner_without_outlet_param_sees_everything(self):
        """No explicit outlet selected (e.g. screens other than Manage
        Accounts) — unchanged, unrestricted behavior."""
        client = APIClient()
        client.force_authenticate(user=self.owner)
        resp = client.get("/api/financial-accounts/")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(len(resp.data["results"]), 3)

    def test_owner_with_outlet_param_sees_that_outlet_plus_shared_only(self):
        client = APIClient()
        client.force_authenticate(user=self.owner)
        resp = client.get(f"/api/financial-accounts/?outlet={self.outlet_a.id}")
        self.assertEqual(resp.status_code, 200, resp.data)
        names = {a["name"] for a in resp.data["results"]}
        self.assertEqual(names, {"Shared DBBL Bank", "Outlet A Mobile Wallet"})

    def test_staff_at_outlet_a_never_sees_outlet_bs_account(self):
        client = APIClient()
        client.force_authenticate(user=self.staff_a)
        resp = client.get("/api/financial-accounts/")
        self.assertEqual(resp.status_code, 200, resp.data)
        names = {a["name"] for a in resp.data["results"]}
        self.assertEqual(names, {"Shared DBBL Bank", "Outlet A Mobile Wallet"})

    def test_owner_can_mark_an_account_shared_via_patch(self):
        client = APIClient()
        client.force_authenticate(user=self.owner)
        resp = client.patch(f"/api/financial-accounts/{self.a_only.id}/", {"outlet": None}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.a_only.refresh_from_db()
        self.assertIsNone(self.a_only.outlet_id)

        resp = client.get(f"/api/financial-accounts/?outlet={self.outlet_b.id}")
        names = {a["name"] for a in resp.data["results"]}
        self.assertIn("Outlet A Mobile Wallet", names)

    def test_outlet_name_surfaced_for_display_null_when_shared(self):
        client = APIClient()
        client.force_authenticate(user=self.owner)
        resp = client.get(f"/api/financial-accounts/{self.shared.id}/")
        self.assertIsNone(resp.data["outlet_name"])
        resp = client.get(f"/api/financial-accounts/{self.a_only.id}/")
        self.assertEqual(resp.data["outlet_name"], "Outlet A")
