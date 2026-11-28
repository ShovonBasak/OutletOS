"""Tests for reports.views.correct_sells's fix_stock / fix_cash toggles.

Real scenario this covers: staff over-recorded a sale (e.g. 10 rice sold
instead of 8), which understates raw stock by 2 AND overstates the day's
cash by 2 units' worth. If the stock side later self-corrects some other way
(e.g. the next morning's Day-Start Stock Check absorbs the discrepancy),
re-running the stock adjustment here would double-count it — so fix_stock
and fix_cash must be independently toggleable.

Run with: python manage.py test reports.tests.test_correct_sells
"""
import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from django.utils import timezone

from catalog.models import (
    Ingredient, Organization, Outlet, PackDefinition, Product, ProductPrice, Recipe, TrackingMode,
)
from closing.models import DailyClosing, DailyClosingSalesLine, LineSource
from finance.models import AccountTransaction, FinancialAccount, SourceType, TransactionType
from stock.models import RawStock
from sales.models import SalesChannel, SettlementType

User = get_user_model()


class CorrectSellsCashStockTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Test Org", slug="test-org-correct-sells")
        self.outlet = Outlet.objects.create(name="Test Outlet", organization=self.org)
        self.staff = User.objects.create_user(
            phone="01700000501", password="x", name="Test Staff", role="STAFF",
            outlet=self.outlet, organization=self.org,
        )
        self.owner = User.objects.create_user(
            phone="01700000502", password="x", name="Test Owner", role="OWNER",
            organization=self.org,
        )

        FinancialAccount.objects.filter(is_primary_cash=True).update(is_primary_cash=False)
        self.cash = FinancialAccount.objects.create(
            organization=self.org, outlet=self.outlet,
            account_type="CASH", name="Test Cash", is_primary_cash=True,
            opening_balance=Decimal("10000"), opening_balance_date=datetime.date(2026, 1, 1),
        )

        self.walk_in = SalesChannel.objects.create(
            organization=self.org,
            name="Walk-in", settlement_type=SettlementType.COLLECTED_AT_OUTLET,
        )

        self.ingredient = Ingredient.objects.create(
            name="Raw Rice", base_unit="portion", tracking_mode=TrackingMode.RECIPE_LINKED,
        )
        PackDefinition.objects.create(
            ingredient=self.ingredient, pieces_per_pack=Decimal("5"),
            cost_per_pack=Decimal("100"), effective_from=datetime.date(2026, 1, 1),
        )
        self.product = Product.objects.create(
            name="Rice", requires_preparation=False,
        )
        Recipe.objects.create(product=self.product, ingredient=self.ingredient, quantity_per_unit=1)
        ProductPrice.objects.create(
            product=self.product, price=Decimal("50.00"), effective_from=datetime.date(2026, 1, 1),
        )
        RawStock.objects.create(outlet=self.outlet, ingredient=self.ingredient, quantity_available=Decimal("20"))

        self.closing_date = datetime.date(2026, 2, 10)
        self.closing = DailyClosing.objects.create(
            outlet=self.outlet, closing_date=self.closing_date, staff=self.staff,
        )
        # Staff mistakenly recorded 10 sold instead of the real 8.
        line = DailyClosingSalesLine(
            daily_closing=self.closing, product=self.product, channel=self.walk_in,
            quantity_sold=10, unit_price=Decimal("50.00"), source=LineSource.STAFF_ENTRY,
        )
        line.recompute()
        line.save()

        self.staff_client = APIClient()
        self.staff_client.force_authenticate(user=self.staff)
        self.owner_client = APIClient()
        self.owner_client.force_authenticate(user=self.owner)

        # Submit -> auto-locks (no stock_counts -> no flag) and posts the
        # (wrong, inflated) cash total to the ledger, exactly like a normal day.
        resp = self.staff_client.post(f"/api/daily-closings/{self.closing.id}/submit/")
        assert resp.status_code == 200, resp.data
        self.cash.refresh_from_db()
        assert self.cash.current_balance == Decimal("10500.00"), self.cash.current_balance

    def _correct(self, **extra):
        body = {
            "outlet": self.outlet.id, "date": str(self.closing_date),
            "corrections": [{"product_id": self.product.id, "new_qty": 8}],
        }
        body.update(extra)
        return self.owner_client.post("/api/reports/correct-sells/", body, format="json")

    def test_default_fixes_both_stock_and_cash(self):
        resp = self._correct()
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertTrue(resp.data["cash_resynced"])

        raw = RawStock.objects.get(outlet=self.outlet, ingredient=self.ingredient)
        self.assertEqual(raw.quantity_available, Decimal("22"))  # 20 + 2 returned

        self.cash.refresh_from_db()
        self.assertEqual(self.cash.current_balance, Decimal("10400.00"))  # 10000 + 8*50

    def test_fix_cash_only_leaves_stock_untouched(self):
        """The reported scenario: stock already self-corrected (e.g. via this
        morning's Day-Start Stock Check), so only cash should be fixed."""
        resp = self._correct(fix_stock=False, fix_cash=True)
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertTrue(resp.data["cash_resynced"])
        self.assertFalse(resp.data["applied"][0]["stock_adjusted"])

        raw = RawStock.objects.get(outlet=self.outlet, ingredient=self.ingredient)
        self.assertEqual(raw.quantity_available, Decimal("20"))  # untouched

        self.cash.refresh_from_db()
        self.assertEqual(self.cash.current_balance, Decimal("10400.00"))  # still corrected

    def test_fix_stock_only_leaves_cash_stale(self):
        resp = self._correct(fix_stock=True, fix_cash=False)
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertFalse(resp.data["cash_resynced"])

        raw = RawStock.objects.get(outlet=self.outlet, ingredient=self.ingredient)
        self.assertEqual(raw.quantity_available, Decimal("22"))

        self.cash.refresh_from_db()
        self.assertEqual(self.cash.current_balance, Decimal("10500.00"))  # unchanged, still stale

    def test_both_off_touches_neither(self):
        resp = self._correct(fix_stock=False, fix_cash=False)
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertFalse(resp.data["cash_resynced"])

        raw = RawStock.objects.get(outlet=self.outlet, ingredient=self.ingredient)
        self.assertEqual(raw.quantity_available, Decimal("20"))
        self.cash.refresh_from_db()
        self.assertEqual(self.cash.current_balance, Decimal("10500.00"))

        # But the sale itself (and hence future reports) is still corrected.
        self.closing.refresh_from_db()
        line = DailyClosingSalesLine.objects.get(daily_closing=self.closing, product=self.product)
        self.assertEqual(line.quantity_sold, 8)

    def test_cash_fix_posts_separate_dated_adjustment_not_a_rewrite(self):
        """The actual ask: never silently edit the original settled entry —
        post a standalone, today-dated correction instead, so both remain
        visible in the account's history."""
        txns_before = list(
            AccountTransaction.objects.filter(
                source_type=SourceType.DAILY_CLOSING, source_id=self.closing.id, account=self.cash,
            )
        )
        self.assertEqual(len(txns_before), 1)
        original = txns_before[0]
        self.assertEqual(original.transaction_type, TransactionType.SALES_COLLECTION)
        self.assertEqual(original.amount, Decimal("500.00"))
        self.assertEqual(original.date, self.closing_date)

        resp = self._correct()
        self.assertEqual(resp.status_code, 200, resp.data)

        # The original entry is untouched — same id, same amount, same date.
        original.refresh_from_db()
        self.assertEqual(original.amount, Decimal("500.00"))
        self.assertEqual(original.date, self.closing_date)

        # A new, separate ADJUSTMENT entry covers just the delta, dated today.
        txns_after = list(
            AccountTransaction.objects.filter(
                source_type=SourceType.DAILY_CLOSING, source_id=self.closing.id, account=self.cash,
            ).order_by("id")
        )
        self.assertEqual(len(txns_after), 2)
        self.assertEqual(txns_after[0].id, original.id)
        correction = txns_after[1]
        self.assertEqual(correction.transaction_type, TransactionType.ADJUSTMENT)
        self.assertEqual(correction.amount, Decimal("-100.00"))
        self.assertEqual(correction.date, timezone.localdate())
        self.assertIn("Rice", correction.note)

        # Net effect still lands on the correct final balance.
        self.cash.refresh_from_db()
        self.assertEqual(self.cash.current_balance, Decimal("10400.00"))

    def test_day_overview_sales_section_reflects_correction(self):
        """Owner -> Day View's Sales section must not keep showing the
        pre-correction quantity — it used to read DailyClosingStockCount
        fields correct_sells never touches, instead of the sales lines it
        actually edits."""
        before = self.owner_client.get(
            f"/api/reports/day-overview/?outlet={self.outlet.id}&date={self.closing_date}"
        )
        self.assertEqual(before.status_code, 200, before.data)
        row = before.data["closing"]["sales_by_product"][0]
        self.assertEqual(row["product_name"], "Rice")
        self.assertEqual(row["total_sold"], 10)
        self.assertEqual(row["walkin_sold"], 10)
        self.assertEqual(Decimal(row["revenue"]), Decimal("500.00"))

        resp = self._correct()
        self.assertEqual(resp.status_code, 200, resp.data)

        after = self.owner_client.get(
            f"/api/reports/day-overview/?outlet={self.outlet.id}&date={self.closing_date}"
        )
        self.assertEqual(after.status_code, 200, after.data)
        row = after.data["closing"]["sales_by_product"][0]
        self.assertEqual(row["total_sold"], 8)
        self.assertEqual(row["walkin_sold"], 8)
        self.assertEqual(Decimal(row["revenue"]), Decimal("400.00"))

    def test_sales_section_shows_pack_breakdown_for_single_ingredient_products(self):
        """Pack breakdown isn't gated on requires_preparation — a single-
        ingredient PREPARED product (e.g. fried chicken from one raw-chicken
        recipe line) has just as meaningful a pack size as a direct-stock
        one. Only a genuinely multi-ingredient product with no designated
        primary ingredient has nothing sensible to show."""
        # Single-ingredient, prepared — must still show a pack size.
        prepped = Product.objects.create(name="Fried Burger", requires_preparation=True)
        prepped_ing = Ingredient.objects.create(
            name="Bun", base_unit="piece", tracking_mode=TrackingMode.RECIPE_LINKED,
        )
        Recipe.objects.create(product=prepped, ingredient=prepped_ing, quantity_per_unit=1)
        PackDefinition.objects.create(
            ingredient=prepped_ing, pieces_per_pack=Decimal("12"),
            cost_per_pack=Decimal("240"), effective_from=datetime.date(2026, 1, 1),
        )
        ProductPrice.objects.create(
            product=prepped, price=Decimal("120.00"), effective_from=datetime.date(2026, 1, 1),
        )
        prepped_line = DailyClosingSalesLine(
            daily_closing=self.closing, product=prepped, channel=self.walk_in,
            quantity_sold=3, unit_price=Decimal("120.00"), source=LineSource.STAFF_ENTRY,
        )
        prepped_line.recompute()
        prepped_line.save()

        # Multi-ingredient, no designated primary — nothing sensible to show.
        combo = Product.objects.create(name="Burger Combo", requires_preparation=True)
        fries_ing = Ingredient.objects.create(
            name="Fries", base_unit="piece", tracking_mode=TrackingMode.RECIPE_LINKED,
        )
        Recipe.objects.create(product=combo, ingredient=prepped_ing, quantity_per_unit=1)
        Recipe.objects.create(product=combo, ingredient=fries_ing, quantity_per_unit=1)
        ProductPrice.objects.create(
            product=combo, price=Decimal("150.00"), effective_from=datetime.date(2026, 1, 1),
        )
        combo_line = DailyClosingSalesLine(
            daily_closing=self.closing, product=combo, channel=self.walk_in,
            quantity_sold=2, unit_price=Decimal("150.00"), source=LineSource.STAFF_ENTRY,
        )
        combo_line.recompute()
        combo_line.save()

        resp = self.owner_client.get(
            f"/api/reports/day-overview/?outlet={self.outlet.id}&date={self.closing_date}"
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        by_name = {r["product_name"]: r for r in resp.data["closing"]["sales_by_product"]}

        # Rice: direct-stock, single ingredient, pack of 5.
        self.assertEqual(Decimal(by_name["Rice"]["pieces_per_pack"]), Decimal("5"))
        # Fried Burger: prepared, but still single-ingredient -> pack of 12.
        self.assertEqual(Decimal(by_name["Fried Burger"]["pieces_per_pack"]), Decimal("12"))
        # Burger Combo: two ingredients, no is_primary set -> no pack shown.
        self.assertIsNone(by_name["Burger Combo"]["pieces_per_pack"])


class CorrectSellsSkipsPeriodicCountIngredientTests(APITestCase):
    """PERIODIC_COUNT ingredients (bags, sticks, sachets with no fixed
    per-product ratio) are never tracked via RawStock — see
    stock.services.consume_for_preparation, the live path this correction
    replays. correct_sells's stock-fix must skip them the same way, or it
    adjusts a RawStock row the live system never reads or writes at all,
    silently drifting a figure nothing else will ever reconcile.

    Run with: python manage.py test reports.tests.test_correct_sells.CorrectSellsSkipsPeriodicCountIngredientTests
    """

    def setUp(self):
        self.org = Organization.objects.create(name="Test Org", slug="test-org-correct-sells-periodic")
        self.outlet = Outlet.objects.create(name="Test Outlet", organization=self.org)
        self.staff = User.objects.create_user(
            phone="01700000601", password="x", name="Test Staff", role="STAFF",
            outlet=self.outlet, organization=self.org,
        )
        self.owner = User.objects.create_user(
            phone="01700000602", password="x", name="Test Owner", role="OWNER", organization=self.org,
        )
        self.walk_in = SalesChannel.objects.create(
            organization=self.org, name="Walk-in", settlement_type=SettlementType.COLLECTED_AT_OUTLET,
        )

        self.meat = Ingredient.objects.create(
            name="Chicken Ball Mix", base_unit="piece", tracking_mode=TrackingMode.RECIPE_LINKED,
        )
        self.stick = Ingredient.objects.create(
            name="Bamboo Stick", base_unit="piece", tracking_mode=TrackingMode.PERIODIC_COUNT,
        )
        self.product = Product.objects.create(name="Chicken Ball", requires_preparation=True)
        Recipe.objects.create(product=self.product, ingredient=self.meat, quantity_per_unit=1, is_primary=True)
        Recipe.objects.create(product=self.product, ingredient=self.stick, quantity_per_unit=1)
        ProductPrice.objects.create(
            product=self.product, price=Decimal("30.00"), effective_from=datetime.date(2026, 1, 1),
        )
        RawStock.objects.create(outlet=self.outlet, ingredient=self.meat, quantity_available=Decimal("100"))
        # Deliberately NO RawStock row for the bamboo stick — exactly the
        # state of a fresh outlet that's never had one, since nothing in the
        # live system ever creates it.

        self.closing_date = datetime.date(2026, 2, 10)
        self.closing = DailyClosing.objects.create(
            outlet=self.outlet, closing_date=self.closing_date, staff=self.staff,
        )
        line = DailyClosingSalesLine(
            daily_closing=self.closing, product=self.product, channel=self.walk_in,
            quantity_sold=10, unit_price=Decimal("30.00"), source=LineSource.STAFF_ENTRY,
        )
        line.recompute()
        line.save()

        self.owner_client = APIClient()
        self.owner_client.force_authenticate(user=self.owner)
        self.staff_client = APIClient()
        self.staff_client.force_authenticate(user=self.staff)
        resp = self.staff_client.post(f"/api/daily-closings/{self.closing.id}/submit/")
        assert resp.status_code == 200, resp.data

    def test_stock_fix_does_not_touch_or_create_periodic_count_raw_stock(self):
        resp = self.owner_client.post("/api/reports/correct-sells/", {
            "outlet": self.outlet.id, "date": str(self.closing_date),
            "corrections": [{"product_id": self.product.id, "new_qty": 8}],
        }, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)

        # The real ingredient was adjusted (10 -> 8 sold means 2 pieces' worth
        # of meat returned to raw stock).
        meat_stock = RawStock.objects.get(outlet=self.outlet, ingredient=self.meat)
        self.assertEqual(meat_stock.quantity_available, Decimal("102"))

        # The PERIODIC_COUNT ingredient must still have no RawStock row at
        # all — the bug created one via RawStock.adjust's get_or_create.
        self.assertFalse(
            RawStock.objects.filter(outlet=self.outlet, ingredient=self.stick).exists()
        )
