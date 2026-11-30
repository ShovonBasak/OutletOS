"""Regression test for StockInRecordViewSet.approve: a missing `transaction`
import in _lock_and_transition_to_approved (split out of approve() without
carrying its local `from django.db import ... transaction` import along) made
every single approval 500 with NameError. No existing test exercised the
approve action end-to-end, so it went undetected.

Run with: python manage.py test stock.tests.test_approve_stock_in
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from catalog.models import Ingredient, Organization, Outlet, PackDefinition, TrackingMode
from stock.models import RawStock, StockInStatus

User = get_user_model()


class ApproveStockInTests(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Test Org", slug="test-org")
        self.outlet = Outlet.objects.create(name="Test Outlet", organization=self.org)
        self.staff = User.objects.create_user(
            phone="01700000201", password="x", name="Test Staff", role="STAFF",
            outlet=self.outlet, organization=self.org,
        )
        self.owner = User.objects.create_user(
            phone="01700000202", password="x", name="Test Owner", role="OWNER",
            organization=self.org,
        )
        self.ingredient = Ingredient.objects.create(
            name="Test Ingredient", base_unit="piece", tracking_mode=TrackingMode.RECIPE_LINKED,
        )

    def _client_as(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_approve_increments_raw_stock(self):
        staff_client = self._client_as(self.staff)
        owner_client = self._client_as(self.owner)

        create_resp = staff_client.post(
            "/api/stock-in/",
            {"outlet": self.outlet.id, "stock_in_date": "2026-01-15", "items": []},
            format="json",
        )
        self.assertEqual(create_resp.status_code, 201, create_resp.data)
        record_id = create_resp.data["id"]

        patch_resp = staff_client.patch(
            f"/api/stock-in/{record_id}/",
            {"items": [{
                "ingredient": self.ingredient.id, "source": "MANUAL",
                "unit_captured": "PIECE", "confirmed_quantity": "10",
            }]},
            format="json",
        )
        self.assertEqual(patch_resp.status_code, 200, patch_resp.data)

        submit_resp = staff_client.post(f"/api/stock-in/{record_id}/submit/")
        self.assertEqual(submit_resp.status_code, 200, submit_resp.data)

        approve_resp = owner_client.post(f"/api/stock-in/{record_id}/approve/")
        self.assertEqual(approve_resp.status_code, 200, approve_resp.data)
        self.assertEqual(approve_resp.data["status"], StockInStatus.APPROVED)

        raw_stock = RawStock.objects.get(outlet=self.outlet, ingredient=self.ingredient)
        self.assertEqual(raw_stock.quantity_available, Decimal("10"))

    def test_approve_never_touches_pack_definition_cost(self):
        """Per-unit purchase cost is a separate, deliberate action (see
        catalog.PackDefinitionViewSet) — approving a stock-in must never
        rewrite it, no matter what total_price the line carries."""
        pack = PackDefinition.objects.create(
            ingredient=self.ingredient, pieces_per_pack=Decimal("1"),
            cost_per_pack=Decimal("50.00"), effective_from="2026-01-01",
        )
        staff_client = self._client_as(self.staff)
        owner_client = self._client_as(self.owner)

        create_resp = staff_client.post(
            "/api/stock-in/",
            {"outlet": self.outlet.id, "stock_in_date": "2026-01-15", "items": []},
            format="json",
        )
        record_id = create_resp.data["id"]
        staff_client.patch(
            f"/api/stock-in/{record_id}/",
            {"items": [{
                "ingredient": self.ingredient.id, "source": "MANUAL",
                "unit_captured": "PACK", "confirmed_quantity": "10",
                "pack_definition": pack.id, "total_price": "999.00",
            }]},
            format="json",
        )
        staff_client.post(f"/api/stock-in/{record_id}/submit/")
        approve_resp = owner_client.post(f"/api/stock-in/{record_id}/approve/")
        self.assertEqual(approve_resp.status_code, 200, approve_resp.data)

        pack.refresh_from_db()
        self.assertEqual(pack.cost_per_pack, Decimal("50.00"))
        self.assertIsNone(pack.effective_to)
        self.assertEqual(
            PackDefinition.objects.filter(ingredient=self.ingredient).count(), 1
        )
