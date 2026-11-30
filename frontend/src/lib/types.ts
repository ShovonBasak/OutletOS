export type Role = "STAFF" | "OWNER" | "ADMIN";

export interface User {
  id: number;
  name: string;
  role: Role;
  outlet: number | null;
  outlet_name: string | null;
  organization: number | null;
  organization_name: string | null;
  phone: string;
  is_active: boolean;
  avatar_url: string | null;
  /** False until the owner finishes the first-login onboarding wizard.
   * Always true for ADMIN (no organization of their own). */
  organization_onboarding_complete: boolean;
}

export type TenantApplicationStatus = "PENDING" | "APPROVED" | "REJECTED";

export interface TenantApplication {
  id: number;
  org_name: string;
  requested_outlet_count: number;
  owner_name: string;
  owner_phone: string;
  status: TenantApplicationStatus;
  submitted_at: string;
  reviewed_by: number | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  rejection_reason: string;
  created_organization: number | null;
}

export type SubscriptionInvoiceStatus = "PENDING" | "PAID";

export interface SubscriptionInvoice {
  id: number;
  organization: number;
  organization_name: string;
  period_start: string;
  period_end: string;
  outlet_count: number;
  price_per_outlet: string;
  amount: string;
  status: SubscriptionInvoiceStatus;
  generated_at: string;
  paid_at: string | null;
  marked_paid_by: number | null;
  marked_paid_by_name: string | null;
}

export interface Outlet {
  id: number;
  name: string;
  address: string;
  is_active: boolean;
  allow_staff_date_selection: boolean;
}

export interface Organization {
  id: number;
  name: string;
  slug: string;
  address: string;
  is_active: boolean;
  created_at: string;
  outlet_count: number;
  onboarding_completed_at: string | null;
}

export type ProductType = "SINGLE" | "COMBO";
export type TrackingMode = "RECIPE_LINKED" | "PERIODIC_COUNT" | "ONE_TIME";

export interface PackDefinition {
  id: number;
  ingredient: number;
  base_unit?: string;
  pieces_per_pack: string;
  cost_per_pack: string;
  cost_per_base_unit?: string;
  effective_from: string;
  effective_to: string | null;
  is_active: boolean;
}

export interface SupplierProductAlias {
  id: number;
  ingredient: number;
  ingredient_name?: string;
  alias_text: string;
  is_active: boolean;
}

export interface Ingredient {
  id: number;
  name: string;
  base_unit: string;
  tracking_mode: TrackingMode;
  group: IngredientGroup;
  is_active: boolean;
  active_pack: PackDefinition | null;
  aliases: SupplierProductAlias[];
  /** PERIODIC_COUNT only — pieces per physical bundle. Read-only here; write via
   * POST /periodic-stock-checks/set-bundle-size/. */
  bundle_size: string | null;
}

/** Slim ingredient shape returned by GET /ingredients/?slim=1.
 *  Used on pages that only need picker data and not aliases or pack cost details. */
export interface IngredientSummary {
  id: number;
  name: string;
  base_unit: string;
  group: IngredientGroup;
  active_pack: { id: number; pieces_per_pack: string } | null;
}

export interface ExtractCandidate {
  raw_text: string;
  suggested_name: string;
  suggested_unit: string;
  suggested_qty_per_pack: number | null;
  cost_per_pack: number | null;
  is_probably_not_ingredient: boolean;
  seen_in_slips: number;
}

export interface ExtractResult {
  slips_processed: number;
  new_count: number;
  skipped_existing: number;
  candidates: ExtractCandidate[];
}

export interface Recipe {
  id: number;
  product: number;
  ingredient: number;
  ingredient_name: string;
  base_unit: string;
  ingredient_tracking_mode: TrackingMode;
  quantity_per_unit: string;
  is_primary: boolean;
}

export interface RecipeProductComponent {
  id: number;
  product: number;
  component_product: number;
  component_name: string;
  quantity_per_unit: string;
}

export interface ComboComponent {
  id: number;
  combo_product: number;
  component_product: number;
  component_name: string;
  quantity_per_combo: number;
}

export interface ProductPrice {
  id: number;
  product: number;
  price: string;
  effective_from: string;
  effective_to: string | null;
  changed_by: number | null;
  changed_by_name: string | null;
  note: string;
  is_active: boolean;
}

export const PRODUCT_CATEGORIES = [
  "Fried Chicken",
  "Snacks",
  "Light Snacks",
  "Meals",
  "Rice & Sides",
  "Beverages",
  "Add-on",
  "Combo",
] as const;
export type ProductCategory = (typeof PRODUCT_CATEGORIES)[number];

export interface Product {
  id: number;
  name: string;
  category: ProductCategory | string;
  product_type: ProductType;
  requires_preparation: boolean;
  /** Computed from the active ProductPrice — read-only in GET responses. */
  selling_price: string;
  /** Full active ProductPrice object, null if no price set yet. Absent on slim list responses. */
  active_price?: ProductPrice | null;
  is_active: boolean;
  components: ComboComponent[];
  recipes: Recipe[];
  product_recipe_components: RecipeProductComponent[];
}

/** Slim product shape returned by /products/?prep=1 — excludes combo components and active_price. */
export interface PrepProduct {
  id: number;
  name: string;
  category: ProductCategory | string;
  requires_preparation: boolean;
  selling_price: string;
  recipes: Recipe[];
  product_recipe_components: RecipeProductComponent[];
}

export type SettlementType = "DIRECT_TO_ACCOUNT" | "COLLECTED_AT_OUTLET";

export interface SalesChannel {
  id: number;
  name: string;
  commission_rate: string;
  settlement_type: SettlementType;
  integration_type: "API_SYNC" | "MANUAL";
  commission_basis: string;
  /** For DIRECT_TO_ACCOUNT channels: the FinancialAccount (type SALES_CHANNEL)
   * that holds this channel's revenue until it's actually settled. */
  holding_account: number | null;
  holding_account_name: string | null;
  is_active: boolean;
  /** Whether the Online sell page should offer an order-report Excel upload
   * for this channel — server-decided (closing.excel_parser has a parser
   * for that platform's export), not a frontend name guess. */
  supports_excel_import: boolean;
}

export type ChannelSettlementStatus = "PENDING" | "RECEIVED" | "PARTIAL" | "DISPUTED";

export interface ChannelSettlement {
  id: number;
  outlet: number;
  channel: number;
  channel_name: string;
  holding_account_name: string | null;
  period_start: string;
  period_end: string;
  expected_amount: string;
  received_amount: string | null;
  received_date: string | null;
  /** Which real account the payout actually landed in — set via mark-received. */
  deposit_account: number | null;
  deposit_account_name: string | null;
  status: ChannelSettlementStatus;
  notes: string;
  variance: string | null;
}

// ---- Operating day (gated staff flow) -------------------------------------
export type OperatingDayStatus =
  | "NOT_STARTED"
  | "STOCK_CONFIRMED"
  | "IN_PROGRESS"
  | "CLOSED";

export type DiscrepancyReason =
  | ""
  | "SPOILED"
  | "MISCOUNTED_YESTERDAY"
  | "SURPLUS_FOUND"
  | "OTHER";

export interface DayStartStockCheck {
  id: number;
  operating_day: number;
  ingredient: number;
  ingredient_name: string;
  ingredient_display_name: string;
  ingredient_group: string;
  base_unit: string;
  system_carried_qty: string;
  confirmed_qty: string;
  discrepancy_qty: string;
  pieces_per_pack: string | null;
  discrepancy_reason: DiscrepancyReason;
  note: string;
}

export interface OperatingDay {
  id: number;
  outlet: number;
  date: string;
  status: OperatingDayStatus;
  started_by: number | null;
  started_at: string | null;
  stock_confirmed_at: string | null;
  carry_forward_confirmed_at: string | null;
  daily_closing: number | null;
  stock_in_unlocked: boolean;
  full_unlocked: boolean;
  /** Absent when fetched with ?slim=1 (layout nav calls). Present on full OperatingDay. */
  stock_checks?: DayStartStockCheck[];
}

// A day-start-stock row (the reconcile list, before it becomes a check).
export interface DayStartStockRow {
  ingredient: number;
  ingredient_name: string;
  ingredient_display_name: string;
  ingredient_group: IngredientGroup;
  primary_product: string;
  base_unit: string;
  pieces_per_pack: string | null;
  system_carried_qty: number;
  confirmed_qty: number;
  discrepancy_reason: DiscrepancyReason;
  note: string;
}

export interface CarryForwardRow {
  stock_count: number;
  product: number;
  product_name: string;
  leftover_available_pieces: number;
  pieces_prepared: number;
}

// ---- Stock in --------------------------------------------------------------
export type StockInStatus = "DRAFT" | "PENDING" | "APPROVED" | "REJECTED";
export type UnitCaptured = "PACK" | "PIECE";

export interface StockInItem {
  id?: number;
  ingredient: number | null;
  ingredient_name?: string;
  /** Supplier-facing name — the active SupplierProductAlias, or ingredient_name
   * if there isn't one. Preferred over ingredient_name wherever staff see it. */
  ingredient_display_name?: string | null;
  base_unit?: string;
  raw_extracted_text?: string;
  source: "SLIP_EXTRACTED" | "MANUAL";
  unit_captured: UnitCaptured;
  extracted_quantity?: string | null;
  confirmed_quantity: string;
  pack_definition: number | null;
  pieces_per_pack?: string | null;
  base_unit_quantity?: string;
  is_unrecognized?: boolean;
  needs_pack_yield?: boolean;
  /** Final cost paid for `confirmed_quantity` of this line — tax/discount
   * already included, no per-unit breakdown. Never fed back into an
   * ingredient's registered per-unit cost (see PackDefinition). */
  total_price?: string | null;
}

export interface StockInSlipImage {
  id: number;
  image: string;
  order: number;
  uploaded_at: string;
}

export interface StockInRecord {
  id: number;
  outlet: number;
  stock_in_date: string;
  invoice_number: string;
  submitted_by: number;
  submitted_by_name: string;
  status: StockInStatus;
  reviewed_by: number | null;
  reviewed_at: string | null;
  /** One or more photographed slip pages, in reading order — a long item
   * list is often split across multiple photos. */
  slip_images: StockInSlipImage[];
  notes: string;
  slip_vat_total?: string | null;
  slip_grand_total?: string | null;
  paid_from_account: number | null;
  paid_from_account_name: string | null;
  created_at: string;
  /** Present on detail/full responses; absent on slim list responses. */
  items?: StockInItem[];
  /** Present only on slim list responses. */
  item_count?: number;
  /** Present only on slim list responses: "Slip", "Manual", or "Slip + manual". */
  source_summary?: string;
  /** Present only on full detail responses. */
  unresolved_count?: number;
}

// ---- Preparation -----------------------------------------------------------
export type PrepSource = "FRESH" | "CARRIED_FORWARD";

export interface PreparationLog {
  id: number;
  outlet: number;
  logged_by: number;
  product: number;
  product_name: string;
  timestamp: string;
  source: PrepSource;
  carried_forward_from: number | null;
  leftover_available_pieces: number | null;
  prep_unit: "PACK" | "PIECE";
  packs_used: string | null;
  pieces_prepared: number;
  wastage_pieces: number | null;
}

/** Slim prep log returned by /preparation-logs/?slim=1. */
export interface PrepLog {
  id: number;
  product: number;
  product_name: string;
  source: PrepSource;
  timestamp: string;
  prep_unit: "PACK" | "PIECE";
  packs_used: string | null;
  pieces_prepared: number;
}

export type IngredientGroup = string; // now a product category string e.g. "Fried Chicken"

// Canonical order for grouping ingredients by the product category they belong to.
export const INGREDIENT_GROUPS: { key: string; icon: string }[] = [
  { key: "Fried Chicken", icon: "🍗" },
  { key: "Snacks",        icon: "🍡" },
  { key: "Light Snacks",  icon: "🍢" },
  { key: "Meals",         icon: "🍔" },
  { key: "Rice & Sides",  icon: "🍚" },
  { key: "Beverages",     icon: "🥤" },
  { key: "Add-on",        icon: "➕" },
  { key: "Combo",         icon: "📦" },
  { key: "Other",         icon: "🗂"  },
];

export interface RawStock {
  id: number;
  ingredient: number;
  ingredient_name: string;
  ingredient_display_name: string;
  ingredient_group: IngredientGroup;
  primary_product: string;
  base_unit: string;
  tracking_mode: TrackingMode;
  quantity_available: string;
  pieces_per_pack: string | null;
  cost_per_base_unit: string | null;
}

/** Slim raw stock returned by /raw-stock/?slim=1. */
export interface RawStockSlim {
  ingredient: number;
  ingredient_name: string;
  ingredient_display_name: string;
  base_unit: string;
  quantity_available: string;
  pieces_per_pack: string | null;
}

export interface DisplayStock {
  id: number;
  product: number;
  product_name: string;
  product_category: string;
  pieces_available: number;
}

/** Slim display stock returned by /display-stock/?slim=1. */
export interface DisplayStockSlim {
  product: number;
  pieces_available: number;
}

// ---- Packaging (periodic count) -------------------------------------------
export interface PackagingLevel {
  ingredient: number;
  ingredient_name: string;
  ingredient_display_name: string;
  ingredient_group: string;
  base_unit: string;
  // How many pieces make up one physical bundle — independent of stock-in's
  // PackDefinition.pieces_per_pack. See Ingredient.bundle_size on the backend.
  bundle_size: string | null;
  current_qty: string;
  cost_per_base_unit: string | null;
  source: "counted" | "counted_plus_stock_in" | "stock_in_derived";
  last_checked_at: string | null;
}

export interface PeriodicStockCheck {
  id: number;
  outlet: number;
  ingredient: number;
  ingredient_name: string;
  base_unit: string;
  checked_at: string;
  checked_by: number;
  checked_by_name: string;
  counted_qty: string;
  stock_in_since_last_check: string;
  consumed_since_last_check: string;
  note: string;
}

export interface PackagingReportRow {
  ingredient: string;
  base_unit: string;
  consumed: string;
  cost: string;
  consumption_ratio: string;
}

export interface PackagingReport {
  start: string;
  end: string;
  total_units_sold: number;
  rows: PackagingReportRow[];
}

// ---- Closing ---------------------------------------------------------------
export type ClosingStatus = "DRAFT" | "SUBMITTED" | "LOCKED";

export interface StockCount {
  id: number;
  product: number;
  product_name: string;
  product_category: string;
  requires_preparation: boolean;
  available_pieces: number;
  wastage_pieces: number;
  remains_pieces: number;
  app_channel_sold: number;
  derived_walkin_sold: number;
  flag: boolean;
  wastage_cost: string;
  unit_price: string;
  remains_value: string;
  pieces_per_pack: string | null;
}

export interface SalesLine {
  id: number;
  product: number;
  product_name: string;
  channel: number;
  channel_name: string;
  quantity_sold: number;
  unit_price: string;
  gross_amount: string;
  net_amount: string;
  source: "STAFF_ENTRY" | "SYSTEM_DERIVED";
}

export interface PaymentEntry {
  id: number;
  account: number;
  account_name: string;
  is_primary_cash: boolean;
  amount: string;
}

export interface DailyClosing {
  id: number;
  outlet: number;
  closing_date: string;
  staff: number;
  staff_name: string;
  status: ClosingStatus;
  stock_counts: StockCount[];
  sales_lines: SalesLine[];
  channel_discounts: { id: number; channel: number; channel_name: string; discount_amount: string }[];
  payments: PaymentEntry[];
  total_sale: string;
  channel_day_net_revenue: string;
  online_payments: string;
  total_offline_sales: string;
  computed_cash: string;
  has_flag: boolean;
  carried_forward_value: string;
}

export interface ProductPerformanceRow {
  product_id: number;
  product_name: string;
  category: string;
  units_sold: number;
  gross_revenue: string;
  net_revenue: string;
  cogs: string;
  gross_profit: string;
  margin_pct: string;
}

export interface ProductPerformanceResponse {
  rows: ProductPerformanceRow[];
  total_count: number;
}

export interface ChannelBreakdownRow {
  channel_id: number;
  channel_name: string;
  units_sold: number;
  gross_revenue: string;
  commission: string;
  platform_discount: string;
  net_revenue: string;
}

export interface StockValueRow {
  ingredient_id: number;
  ingredient_name: string;
  display_name: string;
  group: IngredientGroup;
  quantity: string;
  base_unit: string;
  cost_per_unit: string;
  value: string;
}

export interface StockValueReport {
  total_value: string;
  rows: StockValueRow[];
}

export interface DailyTrendRow {
  date: string;
  units_sold: number;
  revenue: string;
}

export interface Pnl {
  start: string;
  end: string;
  gross_revenue: string;
  commission_total: string;
  channel_discount: string;
  revenue: string;
  cogs: string;
  gross_profit: string;
  wastage_cost: string;
  shrinkage_cost: string;
  packaging_cost: string;
  fixed_costs: string;
  variable_costs: string;
  adhoc_costs: string;
  other_income: string;
  net_profit: string;
}

export interface DashboardSummary {
  date: string;
  pnl_today: Pnl;
  pending_stock_ins: number;
  closings_awaiting_review: number;
}

export interface DashboardDailyRow {
  date: string;
  units_sold: number;
  revenue: string;
  cogs: string;
}

export interface DashboardProductRow {
  product_name: string;
  category: string;
  units_sold: number;
  revenue: string;
  cogs: string;
  gross_profit: string;
  margin_pct: string;
}

export interface DashboardChannelRow {
  channel: string;
  units_sold: number;
  revenue: string;
  commission: string;
}

export interface DashboardData {
  start: string;
  end: string;
  pnl: Pnl;
  daily: DashboardDailyRow[];
  top_products: DashboardProductRow[];
  top_products_total: number;
  channels: DashboardChannelRow[];
}


export interface ChannelMenuMapItem {
  id: number;
  menu_map: number;
  product: number;
  product_name: string;
  quantity: number;
}

export interface ChannelMenuMap {
  id: number;
  channel: number;
  channel_name: string;
  external_name: string;
  items: ChannelMenuMapItem[];
  is_active: boolean;
}

export interface ChannelPromotion {
  id: number;
  channel: number | null;
  product: number | null;
  discount_type: "PERCENTAGE" | "FIXED_AMOUNT";
  value: string;
  effective_from: string;
  effective_to: string | null;
  is_active: boolean;
}

export interface OrderLevelOffer {
  id: number;
  channel: number | null;
  description: string;
  threshold_amount: string;
  discount_type: "PERCENTAGE" | "FIXED_AMOUNT";
  value: string;
  effective_from: string;
  effective_to: string | null;
  is_active: boolean;
}

export interface CostCategory {
  id: number;
  name: string;
  cost_type: "FIXED" | "VARIABLE" | "ADHOC";
}

export type ExpenseSource = "CASH" | "BKASH";

export interface Expense {
  id: number;
  outlet: number;
  date: string;
  category: number;
  category_name: string;
  cost_type: string;
  amount: string;
  source: ExpenseSource;
  paid_from_account: number | null;
  paid_from_account_name: string | null;
  description: string;
  recurring: boolean;
}

/** Server-computed totals for the current filter set — the expense list is
 * paginated, so client-side summing over `results` would silently only
 * cover one page. See ExpenseViewSet.summary. */
export interface ExpenseSummary {
  total: string | number;
  count: number;
  by_type: { cost_type: string; amount: string | number }[];
  by_account: { name: string; amount: string | number }[];
}

// ---- Financial Accounts ----------------------------------------------------

export type AccountType = "BANK" | "MOBILE_WALLET" | "CASH" | "SUPPLIER_CREDIT" | "SALES_CHANNEL";

export interface FinancialAccount {
  id: number;
  outlet: number | null;
  /** null when `outlet` is null — the account is shared across every outlet
   * in the organization rather than limited to one. */
  outlet_name: string | null;
  account_type: AccountType;
  account_type_display: string;
  name: string;
  provider: string;
  opening_balance: string;
  opening_balance_date: string;
  is_active: boolean;
  is_primary_cash: boolean;
  accepts_customer_payments: boolean;
  /** Core account the organization always needs (Owner Cash, Shop Cash, CP
   * Supplier Credit) — can be deactivated but the API will refuse to delete
   * it. System-set, not owner-editable. */
  is_protected: boolean;
  /** Whether DELETE would currently succeed — false while is_protected, or
   * the account has ledger history, or it's an active sales channel's
   * holding account. Deactivating is always allowed regardless. */
  can_delete: boolean;
  current_balance: string;
}

export interface FinancialAccountName {
  id: number;
  account_type: AccountType;
  name: string;
  is_active: boolean;
  is_primary_cash: boolean;
  accepts_customer_payments: boolean;
}

export type TransactionType =
  | "SALES_COLLECTION"
  | "EXPENSE_PAYMENT"
  | "TRANSFER_IN"
  | "TRANSFER_OUT"
  | "CAPITAL_INJECTION"
  | "OWNER_WITHDRAWAL"
  | "ADJUSTMENT"
  | "SUPPLIER_ORDER_DEDUCTION"
  | "OTHER_INCOME"
  | "CHANNEL_SETTLEMENT";

export interface AccountTransaction {
  id: number;
  account: number;
  account_name: string;
  transaction_type: TransactionType;
  transaction_type_display: string;
  amount: string;
  date: string;
  source_type: string;
  source_id: number | null;
  entered_by: number;
  entered_by_name: string;
  note: string;
  /** The other leg's account name — only set for TRANSFER_IN/TRANSFER_OUT,
   * since a transfer always touches two accounts. */
  counterpart_account_name: string | null;
  balance_before: string;
  balance_after: string;
  created_at: string;
}

export interface AccountTransfer {
  id: number;
  from_account: number;
  from_account_name: string;
  to_account: number;
  to_account_name: string;
  amount: string;
  date: string;
  note: string;
  entered_by: number;
  entered_by_name: string;
}

export interface CapitalTransaction {
  id: number;
  account: number;
  account_name: string;
  direction: "INJECTION" | "WITHDRAWAL";
  direction_display: string;
  amount: string;
  date: string;
  note: string;
  entered_by: number;
  entered_by_name: string;
}

export interface AccountBalanceCheck {
  id: number;
  account: number;
  account_name: string;
  checked_at: string;
  checked_by: number;
  checked_by_name: string;
  system_balance: string;
  actual_balance: string;
  discrepancy: string;
  reason: string;
  reason_display: string;
  note: string;
}

export interface OtherIncomeCategory {
  id: number;
  name: string;
}

export interface OtherIncome {
  id: number;
  outlet: number;
  date: string;
  category: number;
  category_name: string;
  amount: string;
  received_into_account: number | null;
  received_into_account_name: string | null;
  description: string;
}

/** Server-computed totals for the current filter set — the list is
 * paginated, so client-side summing over `results` would silently only
 * cover one page. See OtherIncomeViewSet.summary. */
export interface OtherIncomeSummary {
  total: string | number;
  count: number;
  by_category: { name: string; amount: string | number }[];
  by_account: { name: string; amount: string | number }[];
}

export interface PurchaseSummaryRecord {
  id: number;
  date: string;
  invoice_number: string;
  amount: string;
  source: "slip_total" | "line_totals" | "computed";
}

export interface PurchaseSummary {
  start: string;
  end: string;
  total: string;
  record_count: number;
  records: PurchaseSummaryRecord[];
  daily: { date: string; amount: string }[];
}

export interface ShrinkageRow {
  date: string;
  ingredient: string;
  base_unit: string;
  system_qty: string;
  confirmed_qty: string;
  shortfall_qty: string;
  cost_per_unit: string;
  cost: string;
  reason: string;
  note: string;
}

export interface ShrinkageDetail {
  start: string;
  end: string;
  total: string;
  rows: ShrinkageRow[];
}

// ---- Owner day overview ---------------------------------------------------

export interface DayOverviewStockCheck {
  ingredient: string;
  base_unit: string;
  system_qty: string;
  confirmed_qty: string;
  discrepancy_qty: string;
  discrepancy_reason: string;
  note: string;
  shrinkage_cost: string;
  pieces_per_pack: string | null;
  ingredient_group: IngredientGroup;
}

export interface DayOverviewStockIn {
  id: number;
  status: StockInStatus;
  item_count: number;
  submitted_by_name: string;
  notes: string;
  invoice_number: string;
}

export interface DayOverviewPrepLog {
  id: number;
  product_name: string;
  product_category: string;
  source: PrepSource;
  prep_unit: "PACK" | "PIECE";
  packs_used: string | null;
  pieces_prepared: number;
  wastage_pieces: number | null;
  timestamp: string;
  selling_price: string;
}

export interface DayOverviewDisplayStock {
  product_name: string;
  product_category: string;
  pieces_available: number;
  requires_preparation: boolean;
  selling_price: string;
  purchase_price: string | null;
  pieces_per_pack: string | null;
}

export interface DayOverviewRawStock {
  ingredient: string;
  base_unit: string;
  quantity_available: string;
  cost_per_base_unit: string;
  ingredient_group: IngredientGroup;
  primary_product: string;
  pieces_per_pack: string | null;
}

export interface DayOverviewSalesProduct {
  product_name: string;
  product_category: string;
  walkin_sold: number;
  online_sold: number;
  total_sold: number;
  selling_price: string;
  revenue: string;
  /** Direct-stock products only (no prep step) — same convention as the
   * Display/Raw stock sections. Null for prepared products. */
  pieces_per_pack: string | null;
}

export interface DayOverviewClosing {
  id: number;
  status: ClosingStatus;
  total_sale: string;
  channel_day_net_revenue: string;
  online_payments: string;
  total_offline_sales: string;
  computed_cash: string;
  has_flag: boolean;
  flagged_products: { product_name: string; derived_walkin_sold: number }[];
  payments: { account_name: string; is_primary_cash: boolean; amount: string }[];
  stock_counts_wastage: { product_name: string; wastage_pieces: number }[];
  stock_counts_remains: {
    product_name: string;
    product_category: string;
    remains_pieces: number;
    unit_price: string;
    remains_value: string;
  }[];
  total_remains_value: string;
  sales_by_product: DayOverviewSalesProduct[];
}

export interface DayOverviewTransaction {
  id: number;
  account_name: string;
  account_type: string;
  transaction_type: string;
  amount: string;
  note: string;
}

export interface DayOverviewPeriodicCheck {
  id: number;
  ingredient_name: string;
  base_unit: string;
  counted_qty: string;
  consumed_since_last_check: string;
  stock_in_since_last_check: string;
  note: string;
  checked_at: string;
  checked_by_name: string;
}

export interface DayOverviewSupplyStockIn {
  ingredient_name: string;
  base_unit: string;
  quantity_added: string;
  approved_at: string | null;
  approved_by_name: string;
}

export interface DayOverview {
  date: string;
  operating_day: {
    id: number;
    status: OperatingDayStatus;
    started_at: string | null;
    stock_confirmed_at: string | null;
    carry_forward_confirmed_at: string | null;
  } | null;
  day_start_checks: DayOverviewStockCheck[];
  stock_ins: DayOverviewStockIn[];
  prep_logs: DayOverviewPrepLog[];
  display_stock: DayOverviewDisplayStock[];
  raw_stock: DayOverviewRawStock[];
  closing: DayOverviewClosing | null;
  pnl: {
    gross_revenue: string;
    commission_total: string;
    channel_discount: string;
    revenue: string;
    net_profit: string;
    cogs: string;
    gross_profit: string;
  };
  transactions: DayOverviewTransaction[];
  periodic_checks: DayOverviewPeriodicCheck[];
  supply_stock_ins: DayOverviewSupplyStockIn[];
  supply_opening_levels: Record<string, string>;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

/** One product's daily-sold history + current makeable stock, from
 * /reports/sell-history/. `stock` = units still makeable from current raw
 * ingredient stock (null when the product has no recipe rows to compute it). */
export interface SellHistoryRow {
  id: number;
  name: string;
  category: string;
  daily: Record<string, number>;
  /** Units of this product the RAW INGREDIENT stock could make that day —
   * day-start reading plus anything approved-stock-in received that same
   * day — at the bottleneck ingredient (same rule as `stock`). NOT how many
   * were actually prepared, which is a staffing/time decision that can
   * under-report real supply. Null when there's no day-start reading for
   * that date. Lets a quiet day be read correctly: no/low raw stock that day
   * vs. stock was there and it just didn't sell. */
  daily_stock: Record<string, number | null>;
  total: number;
  stock: number | null;
  /** Raw quantity/pack size of `stock`'s bottleneck ingredient — feed into
   * packBreakdown() to show "1 pack + 2 piece" alongside the makeable-now
   * number. Null when `stock` is null (no recipe ingredients to compute it). */
  stock_pack: { quantity_available: string; pieces_per_pack: string | null; base_unit: string } | null;
}

/** How long the shop was open on a given date — opened_at is when staff
 * started the day, closed_at is when the closing was submitted; hours_open
 * is null if either is missing (day not yet closed) or the day is still open. */
export interface DateHours {
  opened_at: string | null;
  closed_at: string | null;
  hours_open: number | null;
}

export interface SellHistoryResponse {
  dates: string[];
  rows: SellHistoryRow[];
  date_hours: Record<string, DateHours>;
  range_clamped: boolean;
}

/** Per-ingredient breakdown behind a SellHistoryRow's `stock` figure, from
 * /reports/product-stock-detail/ — explains which ingredient is the
 * bottleneck when a multi-ingredient product's stock is low. */
export interface ProductStockIngredient {
  ingredient_id: number;
  ingredient_name: string;
  base_unit: string;
  quantity_available: string;
  quantity_per_unit: string;
  pieces_possible: number;
  pieces_per_pack: string | null;
  /** Packaging/supply ingredient (bamboo sticks, sauce sachets, etc.) —
   * shown for context but never the bottleneck; it's tracked separately via
   * a coarse consumption-ratio signal, not a per-unit blocker. */
  is_periodic: boolean;
  is_bottleneck: boolean;
}

export interface ProductStockDetail {
  product_id: number;
  product_name: string;
  current_stock: number | null;
  ingredients: ProductStockIngredient[];
}
