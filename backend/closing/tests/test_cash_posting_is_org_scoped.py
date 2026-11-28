"""Regression test for a real cross-organization bug: closing/services.py's
primary-cash lookup (sync_cash_payment_entry, post_cash_correction) and
DailyClosingViewSet.payments all used to run `FinancialAccount.objects.
filter(is_primary_cash=True).first()` with NO organization filter at all.
With two organizations in the database, that query returns whichever one
sorts/ties first — in practice, a day closed for Organization B could post
its cash collection onto Organization A's "Shop Cash" instead of its own.

Caught via a real symptom report: "the corresponding shop cash doesn't seem
to be updated" after closing a day, reproducible for every outlet of the
affected (non-first) organization.

Run with: python manage.py test closing.tests.test_cash_posting_is_org_scoped
"""
import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from catalog.models import Organization, Outlet, Product
from closing.models import DailyClosing, DailyClosingSalesLine, LineSource
from finance.models import AccountTransaction, FinancialAccount, SourceType
from sales.models import SalesChannel, SettlementType

User = get_user_model()


class CashPostingIsOrgScopedTests(APITestCase):
    def setUp(self):
        # Org A is created FIRST and named so its "Shop Cash" would sort/tie
        # first in an unscoped query — exactly the shape of the real bug.
        self.org_a = Organization.objects.create(name="Alpha Shop", slug="alpha-shop-cash-scoped")
        self.org_b = Organization.objects.create(name="Beta Shop", slug="beta-shop-cash-scoped")

        self.outlet_a = Outlet.objects.create(name="Alpha Outlet", organization=self.org_a)
        self.outlet_b = Outlet.objects.create(name="Beta Outlet", organization=self.org_b)

        self.cash_a = FinancialAccount.objects.create(
            account_type="CASH", name="Shop Cash", is_primary_cash=True,
            opening_balance=Decimal("1000"), opening_balance_date=datetime.date(2026, 1, 1),
            organization=self.org_a, outlet=self.outlet_a,
        )
        self.cash_b = FinancialAccount.objects.create(
            account_type="CASH", name="Shop Cash", is_primary_cash=True,
            opening_balance=Decimal("2000"), opening_balance_date=datetime.date(2026, 1, 1),
            organization=self.org_b, outlet=self.outlet_b,
        )

        self.channel_b = SalesChannel.objects.create(
            name="Walk-in", settlement_type=SettlementType.COLLECTED_AT_OUTLET, organization=self.org_b,
        )
        self.staff_b = User.objects.create_user(
            phone="01700000601", password="x", name="Beta Staff", role="STAFF",
            outlet=self.outlet_b, organization=self.org_b,
        )
        self.product = Product.objects.create(name="Test Item", requires_preparation=False)
        self.client = APIClient()

    def test_closing_org_bs_day_never_posts_to_org_as_cash(self):
        closing = DailyClosing.objects.create(
            outlet=self.outlet_b, closing_date=datetime.date(2026, 3, 1), staff=self.staff_b,
        )
        line = DailyClosingSalesLine(
            daily_closing=closing, product=self.product, channel=self.channel_b,
            quantity_sold=1, unit_price=Decimal("750"), source=LineSource.STAFF_ENTRY,
        )
        line.recompute()
        line.save()

        self.client.force_authenticate(user=self.staff_b)
        resp = self.client.post(f"/api/daily-closings/{closing.id}/submit/")
        self.assertEqual(resp.status_code, 200, resp.data)

        self.cash_a.refresh_from_db()
        self.cash_b.refresh_from_db()

        self.assertEqual(self.cash_a.current_balance, Decimal("1000.00"), "leaked into the other org's cash")
        self.assertEqual(self.cash_b.current_balance, Decimal("2750.00"))

        self.assertFalse(
            AccountTransaction.objects.filter(
                account=self.cash_a, source_type=SourceType.DAILY_CLOSING,
            ).exists()
        )
        txn = AccountTransaction.objects.get(account=self.cash_b, source_type=SourceType.DAILY_CLOSING)
        self.assertEqual(txn.amount, Decimal("750.00"))
