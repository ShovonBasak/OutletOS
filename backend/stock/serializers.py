from rest_framework import serializers

from .models import (
    DayStartStockCheck,
    DisplayStock,
    FryerOilChange,
    OperatingDay,
    PeriodicStockCheck,
    PrepSource,
    PrepUnit,
    PreparationLog,
    RawStock,
    StockInItem,
    StockInRecord,
    StockInSlipImage,
    UnitCaptured,
)


class StockInSlipImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockInSlipImage
        fields = ["id", "image", "order", "uploaded_at"]
        read_only_fields = fields


class StockInItemSerializer(serializers.ModelSerializer):
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    # Supplier-facing name, preferred over the canonical ingredient_name when
    # one's on file — same convention as RawStockSerializer/
    # DayStartStockCheckSerializer's own ingredient_display_name, so the same
    # ingredient reads the same way everywhere staff sees it.
    ingredient_display_name = serializers.SerializerMethodField()
    base_unit = serializers.CharField(source="ingredient.base_unit", read_only=True)
    pieces_per_pack = serializers.DecimalField(
        source="pack_definition.pieces_per_pack",
        max_digits=10, decimal_places=3, read_only=True,
    )
    base_unit_quantity = serializers.SerializerMethodField()
    is_unrecognized = serializers.SerializerMethodField()
    needs_pack_yield = serializers.SerializerMethodField()

    class Meta:
        model = StockInItem
        fields = [
            "id", "ingredient", "ingredient_name", "ingredient_display_name",
            "base_unit", "raw_extracted_text",
            "source", "unit_captured", "extracted_quantity", "confirmed_quantity",
            "pack_definition", "pieces_per_pack", "base_unit_quantity",
            "total_price",
            "is_unrecognized", "needs_pack_yield",
        ]

    def get_ingredient_display_name(self, obj):
        if not obj.ingredient_id:
            return None
        alias = next((a for a in obj.ingredient.aliases.all() if a.is_active), None)
        return alias.alias_text if alias else obj.ingredient.name

    def get_base_unit_quantity(self, obj):
        return obj.base_unit_quantity()

    def get_is_unrecognized(self, obj):
        return obj.ingredient_id is None

    def get_needs_pack_yield(self, obj):
        return (
            obj.ingredient_id is not None
            and obj.unit_captured == UnitCaptured.PACK
            and obj.pack_definition_id is None
        )


class StockInRecordListSerializer(serializers.ModelSerializer):
    """Slim header-only serializer for list views. Items are NOT included.
    Requires annotated queryset fields: item_count, slip_item_count, manual_item_count."""

    submitted_by_name = serializers.CharField(source="submitted_by.name", read_only=True)
    paid_from_account_name = serializers.SerializerMethodField()
    item_count = serializers.IntegerField(read_only=True)
    source_summary = serializers.SerializerMethodField()
    slip_images = StockInSlipImageSerializer(many=True, read_only=True)

    class Meta:
        model = StockInRecord
        fields = [
            "id", "outlet", "stock_in_date", "invoice_number",
            "submitted_by", "submitted_by_name", "status",
            "reviewed_at", "slip_images", "notes",
            "slip_grand_total", "paid_from_account", "paid_from_account_name",
            "created_at", "item_count", "source_summary",
        ]

    def get_paid_from_account_name(self, obj):
        return obj.paid_from_account.name if obj.paid_from_account_id else None

    def get_source_summary(self, obj):
        slip = getattr(obj, "slip_item_count", 0) or 0
        manual = getattr(obj, "manual_item_count", 0) or 0
        if slip > 0 and manual > 0:
            return "Slip + manual"
        if slip > 0:
            return "Slip"
        return "Manual"


class StockInRecordSerializer(serializers.ModelSerializer):
    items = StockInItemSerializer(many=True, required=False)
    slip_images = StockInSlipImageSerializer(many=True, read_only=True)
    submitted_by_name = serializers.CharField(source="submitted_by.name", read_only=True)
    paid_from_account_name = serializers.SerializerMethodField()
    unresolved_count = serializers.SerializerMethodField()
    # Explicit default (not just required=False) — invoice_number participates
    # in a conditional UniqueConstraint, and DRF's auto-generated
    # UniqueTogetherValidator forces participating fields to be present in
    # `attrs` regardless of their own `required` flag. Without a default here,
    # omitting invoice_number (the normal case: "+ New" creates a blank DRAFT,
    # the invoice number is filled in later) fails with a spurious "This field
    # is required" 400 that the frontend had no error handling to surface —
    # this is what broke the New button for staff.
    invoice_number = serializers.CharField(
        max_length=100, required=False, allow_blank=True, default=""
    )

    class Meta:
        model = StockInRecord
        fields = [
            "id", "outlet", "stock_in_date", "invoice_number", "submitted_by", "submitted_by_name",
            "status", "reviewed_by", "reviewed_at", "slip_images", "notes",
            "slip_subtotal", "slip_discount_total", "slip_vat_total", "slip_grand_total",
            "paid_from_account", "paid_from_account_name",
            "created_at", "items", "unresolved_count",
        ]
        # slip pages are attached via the dedicated multipart upload-slip action.
        read_only_fields = [
            "status", "reviewed_by", "reviewed_at", "created_at",
            "submitted_by",
        ]

    def get_paid_from_account_name(self, obj):
        return obj.paid_from_account.name if obj.paid_from_account_id else None

    def get_unresolved_count(self, obj):
        return len(obj.unresolved_lines)

    def create(self, validated_data):
        items = validated_data.pop("items", [])
        record = StockInRecord.objects.create(**validated_data)
        for item in items:
            StockInItem.objects.create(stock_in_record=record, **item)
        return record

    def update(self, instance, validated_data):
        items = validated_data.pop("items", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if items is not None:
            instance.items.all().delete()
            for item in items:
                StockInItem.objects.create(stock_in_record=instance, **item)
        return instance


class PreparationLogSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = PreparationLog
        fields = [
            "id", "outlet", "logged_by", "product", "product_name", "timestamp",
            "op_date", "source", "carried_forward_from", "leftover_available_pieces",
            "prep_unit", "packs_used", "pieces_prepared", "wastage_pieces",
        ]
        read_only_fields = ["timestamp", "logged_by", "wastage_pieces"]

    def validate(self, attrs):
        source = attrs.get("source", PrepSource.FRESH)
        if source == PrepSource.CARRIED_FORWARD:
            return attrs
        unit = attrs.get("prep_unit", PrepUnit.PIECE)
        if unit == PrepUnit.PACK and not attrs.get("packs_used"):
            raise serializers.ValidationError("packs_used is required for PACK entries.")
        if unit == PrepUnit.PIECE and not attrs.get("pieces_prepared"):
            raise serializers.ValidationError("pieces_prepared is required for PIECE entries.")
        return attrs


class PrepLogSlimSerializer(serializers.ModelSerializer):
    """Slim read-only serializer for the prep log page list (?slim=1)."""

    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = PreparationLog
        fields = [
            "id", "product", "product_name", "source",
            "timestamp", "prep_unit", "packs_used", "pieces_prepared",
        ]


class RawStockSerializer(serializers.ModelSerializer):
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    ingredient_group = serializers.SerializerMethodField()
    primary_product = serializers.SerializerMethodField()
    ingredient_display_name = serializers.SerializerMethodField()
    base_unit = serializers.CharField(source="ingredient.base_unit", read_only=True)
    tracking_mode = serializers.CharField(source="ingredient.tracking_mode", read_only=True)
    pieces_per_pack = serializers.SerializerMethodField()
    cost_per_base_unit = serializers.SerializerMethodField()

    def get_ingredient_group(self, obj):
        from catalog.utils import resolve_ingredient_group
        category_map = self.context.get("ingredient_category_map", {})
        return resolve_ingredient_group(obj.ingredient, category_map)

    def get_primary_product(self, obj):
        product_map = self.context.get("ingredient_product_map", {})
        return product_map.get(obj.ingredient_id, "")

    def get_ingredient_display_name(self, obj):
        alias = next((a for a in obj.ingredient.aliases.all() if a.is_active), None)
        return alias.alias_text if alias else obj.ingredient.name

    def get_pieces_per_pack(self, obj):
        pack = obj.ingredient.active_pack()
        return str(pack.pieces_per_pack) if pack else None

    def get_cost_per_base_unit(self, obj):
        pack = obj.ingredient.active_pack()
        if pack and pack.pieces_per_pack:
            return str(round(pack.cost_per_pack / pack.pieces_per_pack, 4))
        return None

    class Meta:
        model = RawStock
        fields = [
            "id", "outlet", "ingredient", "ingredient_name", "ingredient_display_name",
            "ingredient_group", "primary_product", "base_unit", "tracking_mode",
            "quantity_available", "pieces_per_pack", "cost_per_base_unit",
        ]


class RawStockPrepSerializer(serializers.ModelSerializer):
    """Slim serializer for the prep page (?slim=1). Skips aliases query, group, tracking_mode, cost."""

    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    # No alias lookup — avoids the ingredients__aliases prefetch entirely.
    ingredient_display_name = serializers.CharField(source="ingredient.name", read_only=True)
    base_unit = serializers.CharField(source="ingredient.base_unit", read_only=True)
    pieces_per_pack = serializers.SerializerMethodField()

    def get_pieces_per_pack(self, obj):
        pack = obj.ingredient.active_pack()
        return str(pack.pieces_per_pack) if pack else None

    class Meta:
        model = RawStock
        fields = [
            "ingredient", "ingredient_name", "ingredient_display_name",
            "base_unit", "quantity_available", "pieces_per_pack",
        ]


class DisplayStockSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_category = serializers.CharField(source="product.category", read_only=True)

    class Meta:
        model = DisplayStock
        fields = ["id", "outlet", "product", "product_name", "product_category", "pieces_available"]


class DisplayStockPrepSerializer(serializers.ModelSerializer):
    """Ultra-slim serializer for the prep page (?slim=1). No product join required."""

    class Meta:
        model = DisplayStock
        fields = ["product", "pieces_available"]


class DayStartStockCheckSerializer(serializers.ModelSerializer):
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    ingredient_display_name = serializers.SerializerMethodField()
    ingredient_group = serializers.SerializerMethodField()
    base_unit = serializers.CharField(source="ingredient.base_unit", read_only=True)
    discrepancy_qty = serializers.DecimalField(
        max_digits=12, decimal_places=3, read_only=True
    )
    pieces_per_pack = serializers.SerializerMethodField()

    def get_ingredient_display_name(self, obj):
        alias = next((a for a in obj.ingredient.aliases.all() if a.is_active), None)
        return alias.alias_text if alias else obj.ingredient.name

    def get_pieces_per_pack(self, obj):
        pack = obj.ingredient.active_pack()
        return str(pack.pieces_per_pack) if pack else None

    def get_ingredient_group(self, obj):
        # NOT ingredient.group (a static field that defaults to "Other" and isn't
        # kept up to date) — derive it from the mapped menu item(s), same as
        # RawStockSerializer, so this agrees with every other "raw ingredients by
        # group" view in the app (Stock summary, closing history, owner day view).
        from catalog.utils import build_ingredient_category_map, resolve_ingredient_group
        category_map = self.context.get("ingredient_category_map")
        if category_map is None:
            category_map = build_ingredient_category_map()
        return resolve_ingredient_group(obj.ingredient, category_map)

    class Meta:
        model = DayStartStockCheck
        fields = [
            "id", "operating_day", "ingredient", "ingredient_name",
            "ingredient_display_name", "ingredient_group", "base_unit",
            "system_carried_qty", "confirmed_qty", "discrepancy_qty",
            "pieces_per_pack", "discrepancy_reason", "note",
        ]


class OperatingDaySerializer(serializers.ModelSerializer):
    stock_checks = DayStartStockCheckSerializer(many=True, read_only=True)
    stock_in_unlocked = serializers.BooleanField(read_only=True)
    full_unlocked = serializers.BooleanField(read_only=True)

    class Meta:
        model = OperatingDay
        fields = [
            "id", "outlet", "date", "status", "started_by", "started_at",
            "stock_confirmed_at", "carry_forward_confirmed_at", "daily_closing",
            "stock_in_unlocked", "full_unlocked", "stock_checks",
        ]


class OperatingDaySlimSerializer(serializers.ModelSerializer):
    """Layout-only fields — no stock_checks array. Used with ?slim=1."""
    stock_in_unlocked = serializers.BooleanField(read_only=True)
    full_unlocked = serializers.BooleanField(read_only=True)

    class Meta:
        model = OperatingDay
        fields = [
            "id", "outlet", "date", "status", "started_at",
            "carry_forward_confirmed_at", "daily_closing",
            "stock_in_unlocked", "full_unlocked",
        ]


class PeriodicStockCheckSerializer(serializers.ModelSerializer):
    ingredient_name = serializers.CharField(source="ingredient.name", read_only=True)
    base_unit = serializers.CharField(source="ingredient.base_unit", read_only=True)
    checked_by_name = serializers.CharField(source="checked_by.name", read_only=True)

    class Meta:
        model = PeriodicStockCheck
        fields = [
            "id", "outlet", "ingredient", "ingredient_name", "base_unit",
            "checked_at", "checked_by", "checked_by_name", "counted_qty",
            "stock_in_since_last_check", "consumed_since_last_check", "note",
        ]
        read_only_fields = [
            "checked_at", "checked_by", "stock_in_since_last_check",
            "consumed_since_last_check",
        ]


class FryerOilChangeSerializer(serializers.ModelSerializer):
    logged_by_name = serializers.CharField(source="logged_by.name", read_only=True)

    class Meta:
        model = FryerOilChange
        fields = ["id", "outlet", "pan_number", "changed_at", "logged_by", "logged_by_name", "notes", "created_at"]
        read_only_fields = ["logged_by", "created_at"]
