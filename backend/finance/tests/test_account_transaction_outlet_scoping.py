"""Tests for AccountTransactionViewSet's optional ?outlet= filter — the
outlet-scoped "Recent activity" / transactions ledger should only ever show
activity on accounts relevant to that outlet (its own + every shared
account), matching the same convention as FinancialAccountViewSet.

Run with: python manage.py test finance.tests.test_account_transaction_outlet_scoping
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from catalog.models import Organization, Outlet
from finance import services
from finance.models import AccountType, FinancialAccount

User = get_user_model()


class AccountTransactionOutletScopingTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Golden Bucket", slug="golden-bucket-txn-outlet")
        self.outlet_a = Outlet.objects.create(organization=self.org, name="Outlet A")
        self.outlet_b = Outlet.objects.create(organization=self.org, name="Outlet B")
        self.owner = User.objects.create_user(
            phone="01788899901", password="x", name="Owner", role="OWNER", organization=self.org,
        )
        self.client_ = APIClient()
        self.client_.force_authenticate(user=self.owner)

        self.shared = FinancialAccount.objects.create(
            organization=self.org, outlet=None, account_type=AccountType.CASH,
            name="Owner Cash", opening_balance=0, opening_balance_date="2026-01-01",
        )
        self.a_only = FinancialAccount.objects.create(
            organization=self.org, outlet=self.outlet_a, account_type=AccountType.MOBILE_WALLET,
            name="Outlet A Wallet", opening_balance=0, opening_balance_date="2026-01-01",
        )
        self.b_only = FinancialAccount.objects.create(
            organization=self.org, outlet=self.outlet_b, account_type=AccountType.MOBILE_WALLET,
            name="Outlet B Wallet", opening_balance=0, opening_balance_date="2026-01-01",
        )
        for account, note in [(self.shared, "shared txn"), (self.a_only, "a txn"), (self.b_only, "b txn")]:
            services.post_transaction(
                account=account, transaction_type="ADJUSTMENT", amount=Decimal("10"),
                date="2026-01-02", entered_by=self.owner, source_type="MANUAL", note=note,
            )

    def test_outlet_a_sees_shared_and_its_own_only(self):
        resp = self.client_.get(f"/api/account-transactions/?outlet={self.outlet_a.id}")
        self.assertEqual(resp.status_code, 200, resp.data)
        notes = {t["note"] for t in resp.data["results"]}
        self.assertEqual(notes, {"shared txn", "a txn"})

    def test_outlet_b_sees_shared_and_its_own_only(self):
        resp = self.client_.get(f"/api/account-transactions/?outlet={self.outlet_b.id}")
        self.assertEqual(resp.status_code, 200, resp.data)
        notes = {t["note"] for t in resp.data["results"]}
        self.assertEqual(notes, {"shared txn", "b txn"})

    def test_no_outlet_param_sees_everything_unchanged(self):
        """Backward compatible: omitting ?outlet= (e.g. the org-wide Manage
        screen, or a specific ?account= lookup) still returns everything."""
        resp = self.client_.get("/api/account-transactions/")
        self.assertEqual(resp.status_code, 200, resp.data)
        notes = {t["note"] for t in resp.data["results"]}
        self.assertEqual(notes, {"shared txn", "a txn", "b txn"})

    def test_account_filter_still_works_alongside_outlet(self):
        resp = self.client_.get(
            f"/api/account-transactions/?outlet={self.outlet_a.id}&account={self.shared.id}"
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        notes = {t["note"] for t in resp.data["results"]}
        self.assertEqual(notes, {"shared txn"})
