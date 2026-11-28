"""Tests for FinancialAccountViewSet.create_defaults / finance.services.
seed_default_accounts_for_outlet — seeding one outlet's own default
accounts. Each outlet gets its OWN Owner Cash / Shop Cash / CP Supplier
Credit (never shared — see that function's docstring for why: each
physical location has its own till, its own supplier-credit line, and
Foodpanda/Pathao settle per registered outlet, not once for the org).

Run with: python manage.py test finance.tests.test_create_defaults
"""
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from catalog.models import Organization, Outlet
from finance.models import FinancialAccount

User = get_user_model()


class CreateDefaultsTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Test Org", slug="test-org-create-defaults")
        self.outlet = Outlet.objects.create(name="Test Outlet", organization=self.org)
        self.owner = User.objects.create_user(
            phone="01788888801", password="x", name="Owner", role="OWNER", organization=self.org,
        )
        self.staff = User.objects.create_user(
            phone="01788888802", password="x", name="Staff", role="STAFF",
            outlet=self.outlet, organization=self.org,
        )
        self.owner_client = APIClient()
        self.owner_client.force_authenticate(user=self.owner)
        self.staff_client = APIClient()
        self.staff_client.force_authenticate(user=self.staff)

    def test_creates_exactly_three_accounts_tied_to_this_outlet(self):
        resp = self.owner_client.post(
            "/api/financial-accounts/create-defaults/", {"outlet": self.outlet.id}, format="json"
        )
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(len(resp.data), 3)

        accounts = FinancialAccount.objects.filter(organization=self.org)
        self.assertEqual(accounts.count(), 3)
        names = set(accounts.values_list("name", flat=True))
        self.assertEqual(names, {"Owner Cash", "Shop Cash", "CP Supplier Credit"})

        shop_cash = accounts.get(name="Shop Cash")
        self.assertTrue(shop_cash.is_primary_cash)
        owner_cash = accounts.get(name="Owner Cash")
        self.assertFalse(owner_cash.is_primary_cash)
        supplier_credit = accounts.get(name="CP Supplier Credit")
        self.assertEqual(supplier_credit.account_type, "SUPPLIER_CREDIT")

        # Tied to THIS outlet, not shared — a second outlet in the same org
        # must get its OWN separate set (see test below).
        for account in (shop_cash, owner_cash, supplier_credit):
            self.assertEqual(account.outlet_id, self.outlet.id)
            self.assertTrue(account.is_protected)

    def test_second_outlet_gets_its_own_separate_set(self):
        self.owner_client.post(
            "/api/financial-accounts/create-defaults/", {"outlet": self.outlet.id}, format="json"
        )
        second_outlet = Outlet.objects.create(name="Second Outlet", organization=self.org)
        resp = self.owner_client.post(
            "/api/financial-accounts/create-defaults/", {"outlet": second_outlet.id}, format="json"
        )
        self.assertEqual(resp.status_code, 201, resp.data)

        # 3 + 3 = 6 total rows across the org, never shared between the two.
        self.assertEqual(FinancialAccount.objects.filter(organization=self.org).count(), 6)
        self.assertEqual(
            FinancialAccount.objects.filter(organization=self.org, outlet=self.outlet).count(), 3,
        )
        self.assertEqual(
            FinancialAccount.objects.filter(organization=self.org, outlet=second_outlet).count(), 3,
        )
        # Each outlet has exactly one primary cash account — its own, not
        # unset by the other outlet's (is_primary_cash is unique per
        # (org, outlet), not per org — see FinancialAccountViewSet.
        # partial_update).
        self.assertTrue(
            FinancialAccount.objects.get(outlet=self.outlet, name="Shop Cash").is_primary_cash
        )
        self.assertTrue(
            FinancialAccount.objects.get(outlet=second_outlet, name="Shop Cash").is_primary_cash
        )

        resp = self.owner_client.get(f"/api/financial-accounts/?outlet={second_outlet.id}")
        self.assertEqual(resp.status_code, 200, resp.data)
        ids = {a["id"] for a in resp.data["results"]}
        first_outlet_ids = set(
            FinancialAccount.objects.filter(outlet=self.outlet).values_list("id", flat=True)
        )
        self.assertFalse(ids & first_outlet_ids, "second outlet must not see the first outlet's accounts")

    def test_idempotent_on_repeated_calls(self):
        self.owner_client.post(
            "/api/financial-accounts/create-defaults/", {"outlet": self.outlet.id}, format="json"
        )
        resp = self.owner_client.post(
            "/api/financial-accounts/create-defaults/", {"outlet": self.outlet.id}, format="json"
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(FinancialAccount.objects.filter(organization=self.org).count(), 3)

    def test_staff_forbidden(self):
        resp = self.staff_client.post(
            "/api/financial-accounts/create-defaults/", {"outlet": self.outlet.id}, format="json"
        )
        self.assertEqual(resp.status_code, 403)

    def test_missing_outlet_rejected(self):
        resp = self.owner_client.post("/api/financial-accounts/create-defaults/", {}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_outlet_from_another_org_rejected(self):
        other_org = Organization.objects.create(name="Other Org", slug="other-org-create-defaults")
        other_outlet = Outlet.objects.create(name="Other Outlet", organization=other_org)
        resp = self.owner_client.post(
            "/api/financial-accounts/create-defaults/", {"outlet": other_outlet.id}, format="json"
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(FinancialAccount.objects.filter(organization=self.org).count(), 0)
