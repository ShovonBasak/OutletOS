"""Tests for StockInRecordViewSet.edit_item — correcting one line's
ingredient/quantity/price before approval. DRAFT: staff or owner. PENDING:
owner/admin only (staff loses access the moment they submit). Never available
once APPROVED/REJECTED — this app has no post-approval correction path.

Run with: python manage.py test stock.tests.test_edit_item
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from catalog.models import Ingredient, Organization, Outlet, TrackingMode
from stock.models import StockInItem, StockInRecord, StockInStatus

User = get_user_model()


class EditItemTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Test Org", slug="test-org-edit-item")
        self.outlet = Outlet.objects.create(name="Test Outlet", organization=self.org)
        self.staff = User.objects.create_user(
            phone="01700000301", password="x", name="Test Staff", role="STAFF",
            outlet=self.outlet, organization=self.org,
        )
        self.owner = User.objects.create_user(
            phone="01700000302", password="x", name="Test Owner", role="OWNER",
            organization=self.org,
        )
        self.ingredient = Ingredient.objects.create(
            name="Bun", base_unit="piece", tracking_mode=TrackingMode.RECIPE_LINKED,
        )
        self.other_ingredient = Ingredient.objects.create(
            name="Patty", base_unit="piece", tracking_mode=TrackingMode.RECIPE_LINKED,
        )

    def _client_as(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def _make_record(self, status, confirmed_quantity="10", total_price="100.00"):
        record = StockInRecord.objects.create(
            outlet=self.outlet, stock_in_date="2026-01-15", submitted_by=self.staff,
            status=status,
        )
        item = StockInItem.objects.create(
            stock_in_record=record, ingredient=self.ingredient, source="MANUAL",
            unit_captured="PIECE", confirmed_quantity=Decimal(confirmed_quantity),
            total_price=Decimal(total_price),
        )
        return record, item

    def test_staff_can_edit_draft(self):
        record, item = self._make_record(StockInStatus.DRAFT)
        resp = self._client_as(self.staff).post(
            f"/api/stock-in/{record.id}/edit-item/",
            {"item": item.id, "confirmed_quantity": "12", "total_price": "150.00"},
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        item.refresh_from_db()
        self.assertEqual(item.confirmed_quantity, Decimal("12"))
        self.assertEqual(item.total_price, Decimal("150.00"))

    def test_staff_cannot_edit_pending(self):
        record, item = self._make_record(StockInStatus.PENDING)
        resp = self._client_as(self.staff).post(
            f"/api/stock-in/{record.id}/edit-item/",
            {"item": item.id, "confirmed_quantity": "12"},
            format="json",
        )
        self.assertEqual(resp.status_code, 400, resp.data)
        item.refresh_from_db()
        self.assertEqual(item.confirmed_quantity, Decimal("10"))

    def test_owner_can_edit_pending(self):
        record, item = self._make_record(StockInStatus.PENDING)
        resp = self._client_as(self.owner).post(
            f"/api/stock-in/{record.id}/edit-item/",
            {
                "item": item.id, "ingredient": self.other_ingredient.id,
                "confirmed_quantity": "5", "total_price": "75.50",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        item.refresh_from_db()
        self.assertEqual(item.ingredient_id, self.other_ingredient.id)
        self.assertEqual(item.confirmed_quantity, Decimal("5"))
        self.assertEqual(item.total_price, Decimal("75.50"))

    def test_nobody_can_edit_approved(self):
        record, item = self._make_record(StockInStatus.APPROVED)
        for user in (self.staff, self.owner):
            resp = self._client_as(user).post(
                f"/api/stock-in/{record.id}/edit-item/",
                {"item": item.id, "confirmed_quantity": "999"},
                format="json",
            )
            self.assertEqual(resp.status_code, 400, resp.data)
        item.refresh_from_db()
        self.assertEqual(item.confirmed_quantity, Decimal("10"))

    def test_nobody_can_edit_rejected(self):
        record, item = self._make_record(StockInStatus.REJECTED)
        resp = self._client_as(self.owner).post(
            f"/api/stock-in/{record.id}/edit-item/",
            {"item": item.id, "confirmed_quantity": "999"},
            format="json",
        )
        self.assertEqual(resp.status_code, 400, resp.data)
