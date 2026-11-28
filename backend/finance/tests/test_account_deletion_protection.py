"""Tests for FinancialAccountViewSet.perform_destroy's deletion guards:
is_protected core accounts (Owner Cash, Shop Cash, CP Supplier Credit) can
never be deleted; an account with real ledger history can't be deleted; an
account currently in use as an active SalesChannel's holding_account can't
be deleted either, but only for as long as that channel is actively using
it. Deactivating (is_active=False) is never affected by any of this.

Run with: python manage.py test finance.tests.test_account_deletion_protection
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from catalog.models import Organization, Outlet
from finance import services
from finance.models import AccountType, FinancialAccount
from sales.models import SalesChannel, SettlementType

User = get_user_model()


class AccountDeletionProtectionTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Golden Bucket", slug="golden-bucket-delete-protect")
        self.outlet = Outlet.objects.create(organization=self.org, name="Main")
        self.owner = User.objects.create_user(
            phone="01766655501", password="x", name="Owner", role="OWNER", organization=self.org,
        )
        self.client_ = APIClient()
        self.client_.force_authenticate(user=self.owner)

    def _mk_account(self, name, account_type=AccountType.BANK, is_protected=False):
        return FinancialAccount.objects.create(
            organization=self.org, outlet=self.outlet, account_type=account_type,
            name=name, opening_balance=0, opening_balance_date="2026-01-01",
            is_protected=is_protected,
        )

    def test_create_defaults_marks_core_accounts_protected(self):
        resp = self.client_.post(
            "/api/financial-accounts/create-defaults/", {"outlet": self.outlet.id}, format="json"
        )
        self.assertEqual(resp.status_code, 201, resp.data)
        for row in resp.data:
            self.assertTrue(row["is_protected"])
            self.assertFalse(row["can_delete"])

    def test_protected_account_cannot_be_deleted(self):
        account = self._mk_account("Owner Cash", AccountType.CASH, is_protected=True)
        resp = self.client_.delete(f"/api/financial-accounts/{account.id}/")
        self.assertEqual(resp.status_code, 400)
        self.assertTrue(FinancialAccount.objects.filter(pk=account.id).exists())

    def test_protected_account_can_still_be_deactivated(self):
        account = self._mk_account("Shop Cash", AccountType.CASH, is_protected=True)
        resp = self.client_.patch(
            f"/api/financial-accounts/{account.id}/", {"is_active": False}, format="json"
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        account.refresh_from_db()
        self.assertFalse(account.is_active)

    def test_account_with_ledger_history_cannot_be_deleted(self):
        account = self._mk_account("DBBL Bank")
        services.post_transaction(
            account=account, transaction_type="ADJUSTMENT", amount=Decimal("100"),
            date="2026-01-02", entered_by=self.owner, source_type="MANUAL", note="test",
        )
        resp = self.client_.delete(f"/api/financial-accounts/{account.id}/")
        self.assertEqual(resp.status_code, 400)
        self.assertTrue(FinancialAccount.objects.filter(pk=account.id).exists())

    def test_plain_unused_account_can_be_deleted(self):
        account = self._mk_account("Spare Mobile Wallet", AccountType.MOBILE_WALLET)
        resp = self.client_.delete(f"/api/financial-accounts/{account.id}/")
        self.assertEqual(resp.status_code, 204)
        self.assertFalse(FinancialAccount.objects.filter(pk=account.id).exists())

    def test_holding_account_of_active_channel_cannot_be_deleted(self):
        holding = self._mk_account("Foodpanda Holding", AccountType.SALES_CHANNEL)
        SalesChannel.objects.create(
            organization=self.org, name="Foodpanda",
            settlement_type=SettlementType.DIRECT_TO_ACCOUNT, holding_account=holding,
        )
        resp = self.client_.delete(f"/api/financial-accounts/{holding.id}/")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Foodpanda", resp.data[0])

    def test_holding_account_becomes_deletable_once_channel_is_deactivated(self):
        """The conditional half of the rule: unlike the 3 permanently
        protected accounts, a holding account is only locked while its
        channel is actively using it."""
        holding = self._mk_account("Foodpanda Holding", AccountType.SALES_CHANNEL)
        channel = SalesChannel.objects.create(
            organization=self.org, name="Foodpanda",
            settlement_type=SettlementType.DIRECT_TO_ACCOUNT, holding_account=holding,
        )
        channel.is_active = False
        channel.save(update_fields=["is_active"])

        resp = self.client_.delete(f"/api/financial-accounts/{holding.id}/")
        self.assertEqual(resp.status_code, 204)

    def test_can_delete_flag_matches_actual_delete_outcome(self):
        holding = self._mk_account("Pathao Holding", AccountType.SALES_CHANNEL)
        SalesChannel.objects.create(
            organization=self.org, name="Pathao",
            settlement_type=SettlementType.DIRECT_TO_ACCOUNT, holding_account=holding,
        )
        resp = self.client_.get(f"/api/financial-accounts/{holding.id}/")
        self.assertFalse(resp.data["can_delete"])
