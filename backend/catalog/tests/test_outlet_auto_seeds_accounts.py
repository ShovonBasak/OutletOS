"""Tests for OutletViewSet.perform_create's auto-seeding hook: creating an
outlet (any outlet — first or Nth in the org) must immediately create that
outlet's own Owner Cash / Shop Cash / CP Supplier Credit, and — per active
Direct-to-account sales channel — its own channel holding account. None of
these are shared across outlets; see finance.services.
seed_default_accounts_for_outlet and sales.models.ChannelHoldingAccount.

Run with: python manage.py test catalog.tests.test_outlet_auto_seeds_accounts
"""
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from catalog.models import Organization, Outlet
from finance.models import FinancialAccount
from sales.models import ChannelHoldingAccount, SalesChannel, SettlementType

User = get_user_model()


class OutletAutoSeedsAccountsTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Test Org", slug="test-org-outlet-autoseed")
        self.owner = User.objects.create_user(
            phone="01799988801", password="x", name="Owner", role="OWNER", organization=self.org,
        )
        self.foodpanda = SalesChannel.objects.create(
            organization=self.org, name="Foodpanda", settlement_type=SettlementType.DIRECT_TO_ACCOUNT,
        )
        self.foodi = SalesChannel.objects.create(
            organization=self.org, name="Foodi", settlement_type=SettlementType.COLLECTED_AT_OUTLET,
        )
        self.client_ = APIClient()
        self.client_.force_authenticate(user=self.owner)

    def test_creating_an_outlet_seeds_its_own_core_accounts(self):
        resp = self.client_.post("/api/outlets/", {"name": "First Outlet"}, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        outlet = Outlet.objects.get(pk=resp.data["id"])

        accounts = FinancialAccount.objects.filter(outlet=outlet)
        names = set(accounts.values_list("name", flat=True))
        self.assertIn("Owner Cash", names)
        self.assertIn("Shop Cash", names)
        self.assertIn("CP Supplier Credit", names)
        self.assertTrue(accounts.get(name="Shop Cash").is_primary_cash)

        # Foodpanda (Direct-to-account) gets a holding account + link; Foodi
        # (Collected-at-outlet) does not.
        self.assertIn("Foodpanda Holding", names)
        self.assertFalse(accounts.filter(name__icontains="Foodi").exists())
        link = ChannelHoldingAccount.objects.get(channel=self.foodpanda, outlet=outlet)
        self.assertEqual(link.account.name, "Foodpanda Holding")
        # Just as mandatory/auto-managed as Owner Cash, Shop Cash, Supplier
        # Credit — hidden from the org-wide Manage accounts screen, managed
        # from the outlet's own Accounts page instead.
        self.assertTrue(link.account.is_protected)

    def test_second_outlet_gets_a_separate_holding_account(self):
        resp1 = self.client_.post("/api/outlets/", {"name": "Outlet 1"}, format="json")
        resp2 = self.client_.post("/api/outlets/", {"name": "Outlet 2"}, format="json")
        outlet1 = Outlet.objects.get(pk=resp1.data["id"])
        outlet2 = Outlet.objects.get(pk=resp2.data["id"])

        link1 = ChannelHoldingAccount.objects.get(channel=self.foodpanda, outlet=outlet1)
        link2 = ChannelHoldingAccount.objects.get(channel=self.foodpanda, outlet=outlet2)
        self.assertNotEqual(link1.account_id, link2.account_id)

        shop_cash_1 = FinancialAccount.objects.get(outlet=outlet1, name="Shop Cash")
        shop_cash_2 = FinancialAccount.objects.get(outlet=outlet2, name="Shop Cash")
        self.assertNotEqual(shop_cash_1.id, shop_cash_2.id)
        self.assertTrue(shop_cash_1.is_primary_cash)
        self.assertTrue(shop_cash_2.is_primary_cash)
