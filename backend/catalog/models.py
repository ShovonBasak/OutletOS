from decimal import Decimal

from django.db import models


class Organization(models.Model):
    """A franchise account. The tenant root: every Outlet, and everything that
    hangs off finances, belongs to exactly one Organization. The catalog
    (Product, Ingredient, Recipe, pricing, cost/income types) is deliberately
    NOT organization-scoped — every CP Five Star franchise sells the same menu
    at the same recipe/price, so it's one shared, platform-admin-managed
    source of truth rather than per-tenant rows. Cross-organization access is
    reserved for the ADMIN (platform-admin) role."""

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120, unique=True)
    address = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # Set once, at the end of the Owner's first-login onboarding wizard
    # (Outlet -> Accounts -> Staff). Null = the org still needs to go through
    # it. Deliberately not inferred from "has an Outlet yet" — an owner who
    # creates the Outlet then abandons the wizard before the Accounts step
    # would otherwise reach the main app with no primary-cash account, which
    # the Day-Closing flow depends on existing.
    onboarding_completed_at = models.DateTimeField(null=True, blank=True)
    # Exactly one organization (normally the original CP Five Star outlet)
    # should ever have this set. Its SalesChannel + ChannelMenuMap rows are
    # cloned into every newly created organization — see
    # sales.services.seed_channels_from_template — so a new franchise starts
    # with a working Pathao/Foodi/Foodpanda/Walk-in setup instead of an empty
    # Settings screen. The clones are independent rows the owner can freely
    # edit afterward; this flag has no effect beyond the moment of creation.
    is_channel_template = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Outlet(models.Model):
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="outlets",
    )
    name = models.CharField(max_length=120)
    address = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    # ── Staff feature flags ──────────────────────────────────────────────────
    allow_staff_date_selection = models.BooleanField(
        default=False,
        help_text="Let staff choose which date to log operations for (e.g. back-entering yesterday's data).",
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ProductType(models.TextChoices):
    SINGLE = "SINGLE", "Single"
    COMBO = "COMBO", "Combo"


class Product(models.Model):
    """The sellable/priced thing a customer orders. What's received and stocked
    is now an Ingredient (see below); a Product is linked to the ingredients it's
    made from via Recipe.

    Selling price is version-tracked in ProductPrice — use active_price() to get
    the current value instead of a raw field on this model.

    Global, not organization-scoped — see Organization's docstring."""

    name = models.CharField(max_length=120)
    category = models.CharField(max_length=80, blank=True)
    product_type = models.CharField(
        max_length=10, choices=ProductType.choices, default=ProductType.SINGLE
    )
    requires_preparation = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return self.name

    def active_price(self, as_of=None):
        """Return the effective ProductPrice row on `as_of` (default: today), or None."""
        from django.utils import timezone
        from django.db.models import Q
        ref = as_of or timezone.localdate()
        return self.prices.filter(
            effective_from__lte=ref
        ).filter(
            Q(effective_to__isnull=True) | Q(effective_to__gte=ref)
        ).order_by("-effective_from").first()


class ComboComponent(models.Model):
    """A COMBO is made of one or more SINGLE components; selling the combo
    decrements DisplayStock for each component by quantity_per_combo."""

    combo_product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="components",
        limit_choices_to={"product_type": ProductType.COMBO},
    )
    component_product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="in_combos",
        limit_choices_to={"product_type": ProductType.SINGLE},
    )
    quantity_per_combo = models.PositiveIntegerField(default=1)

    class Meta:
        unique_together = ("combo_product", "component_product")

    def __str__(self):
        return f"{self.combo_product} → {self.quantity_per_combo}× {self.component_product}"


class TrackingMode(models.TextChoices):
    RECIPE_LINKED  = "RECIPE_LINKED",  "Recipe-linked"
    PERIODIC_COUNT = "PERIODIC_COUNT", "Periodic count"
    ONE_TIME       = "ONE_TIME",       "One-time purchase"


class IngredientGroup(models.TextChoices):
    BEVERAGE = "BEVERAGE", "Beverages"
    CHICKEN_PIECE = "CHICKEN_PIECE", "Chicken (Main)"
    SNACK = "SNACK", "Snacks & Balls"
    BURGER_WRAP = "BURGER_WRAP", "Burgers & Wraps"
    SUPPLY = "SUPPLY", "Supplies"
    OTHER = "OTHER", "Other"


class Ingredient(models.Model):
    """The canonical, internal name for a raw material — one row per real-world
    thing you buy, regardless of what a supplier calls it. Stock (RawStock) and
    packs (PackDefinition) live here, not on Product.

    Global, not organization-scoped — see Organization's docstring."""

    name = models.CharField(max_length=120)
    # The countable unit recipes are written in — chosen for what's natural in a
    # recipe (e.g. "portion" for mayo, not "bottle"), so recipe lines stay whole.
    base_unit = models.CharField(max_length=30, default="piece")
    tracking_mode = models.CharField(
        max_length=15, choices=TrackingMode.choices, default=TrackingMode.RECIPE_LINKED
    )
    group = models.CharField(
        max_length=20, choices=IngredientGroup.choices, default=IngredientGroup.OTHER
    )
    is_active = models.BooleanField(default=True)
    # How many base units make up one physical bundle/pack, for the "bundle
    # finished" one-tap consumption shortcut on the staff Packaging screen
    # (periodic-count ingredients only). Deliberately NOT the same value as
    # PackDefinition.pieces_per_pack, which is the stock-in slip's pack-to-piece
    # conversion factor — the two commonly differ. E.g. a supplier slip may
    # report a case of 100 sauce sachets directly as "100 pcs" (unit_captured=
    # PIECE), so pieces_per_pack is irrelevant to that stock-in's math — but the
    # physical bundle staff open and finish during the day is still 100 pieces.
    bundle_size = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def active_pack(self):
        # When pack_definitions is already prefetched, iterate in Python to avoid
        # issuing a new query per ingredient (filter() bypasses the prefetch cache).
        cache = getattr(self, "_prefetched_objects_cache", {})
        if "pack_definitions" in cache:
            return next(
                (p for p in self.pack_definitions.all() if p.effective_to is None),
                None,
            )
        return self.pack_definitions.filter(effective_to__isnull=True).first()

    @property
    def cost_per_base_unit(self):
        pack = self.active_pack()
        if pack:
            return pack.cost_per_base_unit
        return Decimal("0")


class SupplierProductAlias(models.Model):
    """Solves the supplier naming-mismatch problem. OCR/manual entry matches
    against this table first; a resolved-once mapping is remembered here."""

    ingredient = models.ForeignKey(
        Ingredient, on_delete=models.CASCADE, related_name="aliases"
    )
    alias_text = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["alias_text"]

    def __str__(self):
        return f"{self.alias_text} → {self.ingredient}"


class PackDefinition(models.Model):
    """Price-versioned pack size/cost per ingredient so history isn't rewritten
    on change. pieces_per_pack is in the ingredient's base_unit (e.g. 22 for a
    mayo bottle measured in portions)."""

    ingredient = models.ForeignKey(
        Ingredient, on_delete=models.CASCADE, related_name="pack_definitions"
    )
    pieces_per_pack = models.DecimalField(max_digits=10, decimal_places=3)
    cost_per_pack = models.DecimalField(max_digits=10, decimal_places=2)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)  # null = currently active

    class Meta:
        ordering = ["-effective_from"]

    def __str__(self):
        return (
            f"{self.ingredient} — {self.pieces_per_pack} "
            f"{self.ingredient.base_unit}/pack @ ৳{self.cost_per_pack}"
        )

    @property
    def is_active(self):
        return self.effective_to is None

    @property
    def cost_per_base_unit(self):
        if not self.pieces_per_pack:
            return Decimal("0")
        return (self.cost_per_pack / self.pieces_per_pack).quantize(Decimal("0.0001"))


class Recipe(models.Model):
    """Bill of materials: links a sellable Product to the Ingredient(s) it's made
    from and how much of each one unit consumes. Every Product has at least one
    Recipe row (a direct-stock item like a cold drink has one at qty 1)."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="recipes")
    ingredient = models.ForeignKey(
        Ingredient, on_delete=models.PROTECT, related_name="recipes"
    )
    quantity_per_unit = models.DecimalField(max_digits=10, decimal_places=3, default=1)
    is_primary = models.BooleanField(
        default=False,
        help_text=(
            "Designates this ingredient as the pack-size reference for multi-ingredient products. "
            "When set, PACK-mode prep uses this ingredient's pack definition to compute pieces prepared; "
            "all other ingredients are deducted proportionally. At most one per product."
        ),
    )

    class Meta:
        unique_together = ("product", "ingredient")
        ordering = ["id"]

    def __str__(self):
        return f"{self.product} ← {self.quantity_per_unit} {self.ingredient.base_unit} {self.ingredient}"


class RecipeProductComponent(models.Model):
    """A prepared Product that is consumed during preparation of another Product.

    Distinct from Recipe (which links to raw Ingredients / RawStock). This links
    two Products so that preparing `product` pulls `quantity_per_unit` ready pieces
    of `component_product` from its DisplayStock.

    Example: preparing 1 Five-Star Burger consumes 1 ready Ginger Fillet.
    """

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="product_recipe_components"
    )
    component_product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name="used_as_prep_component"
    )
    quantity_per_unit = models.DecimalField(max_digits=10, decimal_places=3, default=1)

    class Meta:
        unique_together = ("product", "component_product")
        ordering = ["id"]

    def __str__(self):
        return f"{self.product} ← {self.quantity_per_unit} pcs {self.component_product} (prep)"


class ProductPrice(models.Model):
    """Version-tracked walk-in (base) selling price for a product.

    Setting a new price never overwrites history — the current active row is
    closed (effective_to = new effective_from − 1) and a new row is opened.
    ChannelPrice / ChannelPromotion still resolve against this base.
    DailyClosingSalesLine.unit_price snapshots the resolved value at sale time,
    so historical revenue figures are always accurate regardless of later changes.
    """

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="prices"
    )
    price = models.DecimalField(max_digits=10, decimal_places=2)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    changed_by = models.ForeignKey(
        "accounts.User",
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="product_price_changes",
    )
    note = models.TextField(blank=True)

    class Meta:
        ordering = ["-effective_from"]

    def __str__(self):
        return (
            f"{self.product} ৳{self.price} from {self.effective_from}"
            + (f" to {self.effective_to}" if self.effective_to else " (current)")
        )

    @property
    def is_active(self):
        return self.effective_to is None


class TenantApplicationStatus(models.TextChoices):
    PENDING  = "PENDING",  "Pending"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class TenantApplication(models.Model):
    """A prospective franchise owner's self-service application. Approving one
    creates the Organization + first OWNER login in one shot — see
    TenantApplicationViewSet.approve. Deliberately does NOT create an Outlet;
    that's the first step of the new owner's onboarding wizard."""

    org_name = models.CharField(max_length=120)
    # The applicant's stated plan at signup — shown as a live price estimate
    # on the /apply form and surfaced to the admin reviewing this
    # application. Purely a quote: it's never copied onto Organization and
    # never gates anything — actual billing (see billing.models) is metered
    # off however many Outlet rows the owner actually creates and keeps
    # active, counted fresh each billing period.
    requested_outlet_count = models.PositiveIntegerField(default=1)
    owner_name = models.CharField(max_length=120)
    owner_phone = models.CharField(max_length=20)
    # Hashed once at submit time via django.contrib.auth.hashers.make_password —
    # never the raw password. Named password_hash (not `password`) so it's never
    # mistaken for a live-auth field.
    password_hash = models.CharField(max_length=255)
    status = models.CharField(
        max_length=10, choices=TenantApplicationStatus.choices,
        default=TenantApplicationStatus.PENDING,
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(
        "accounts.User", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="tenant_applications_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    created_organization = models.ForeignKey(
        Organization, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="tenant_applications",
    )

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"{self.org_name} ({self.status})"
