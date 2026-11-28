// Owner desktop/mobile nav. ADMIN never reaches these screens — it has its
// own separate section entirely, under /admin/*, with its own layout and
// nav (see src/app/admin/nav.ts). OWNER is the only role this file serves.
//
// Two genuinely different kinds of page live here, and they're kept in two
// separate structures rather than one list with a label, per the standard
// multi-location SaaS pattern (Toast/Square-style "location settings" vs
// "business settings", GitHub-style repo vs org settings): a location
// switcher should never be tangled with settings management, and org-wide
// config should be impossible to mistake for "just another sidebar group."
//   - OWNER_NAV   — scoped to whichever outlet is currently selected
//                   (see lib/ownerOutlet.tsx). The main, collapsible,
//                   day-to-day sidebar.
//   - OWNER_ORG_NAV — applies to the organization as a whole regardless of
//                   which outlet is selected (sales channels, pricing,
//                   staff/outlets themselves, account-wide money). Rendered
//                   as its own visually distinct block — different header,
//                   different background tint, not a collapsible accordion
//                   — so it reads as a different KIND of thing, not one
//                   more category among equals. See app/owner/layout.tsx.

export interface NavItem {
  href: string;
  label: string;
  // Optional because MobileTab (below) extends NavItem but bundles several
  // pages under one tab (e.g. "More") where a single scope wouldn't apply.
  scope?: "outlet" | "org";
}
export interface NavGroup {
  group: string;
  items: NavItem[];
}

export const OWNER_NAV: NavGroup[] = [
  {
    group: "Overview",
    items: [
      { href: "/owner",          label: "Day overview", scope: "outlet" },
      { href: "/owner/analytics", label: "Dashboard",    scope: "outlet" },
    ],
  },
  {
    group: "Approvals",
    items: [
      { href: "/owner/stock-in", label: "Stock in", scope: "outlet" },
      { href: "/owner/closings", label: "Closings", scope: "outlet" },
    ],
  },
  {
    group: "Reports",
    items: [
      { href: "/owner/stock",            label: "Stock levels",      scope: "outlet" },
      { href: "/owner/sales",            label: "Sales report",      scope: "outlet" },
      { href: "/owner/sell-history",     label: "Sell history",      scope: "outlet" },
      { href: "/owner/stock-in-history", label: "Stock in history",  scope: "outlet" },
      { href: "/owner/settlements",      label: "Settlements",       scope: "outlet" },
      { href: "/owner/pnl",              label: "Profit & loss",     scope: "outlet" },
      { href: "/owner/packaging",        label: "Packaging report",  scope: "outlet" },
      { href: "/owner/fryer-oil",        label: "Fryer oil changes", scope: "outlet" },
    ],
  },
  {
    group: "Analyst",
    items: [
      { href: "/owner/analyst", label: "Order planner", scope: "outlet" },
    ],
  },
  {
    group: "Manage",
    items: [
      // Balance overview, recent activity, move money — scoped to shared
      // accounts + this outlet's own (see FinancialAccountViewSet's ?outlet=
      // filter). CRUD/classification of accounts themselves lives in
      // OWNER_ORG_NAV's "Manage accounts" instead — that's organization-wide.
      { href: "/owner/accounts",         label: "Accounts",         scope: "outlet" },
      { href: "/owner/sell-corrections", label: "Sell corrections", scope: "outlet" },
      { href: "/owner/expenses",         label: "Expenses",         scope: "outlet" },
      { href: "/owner/other-income",     label: "Other income",     scope: "outlet" },
    ],
  },
  {
    // Deliberately holds only the ONE settings page that genuinely varies by
    // outlet (name/address, the staff date-selection toggle) — every other
    // settings-flavored page lives in OWNER_ORG_NAV instead.
    group: "Settings",
    items: [
      { href: "/owner/settings/outlet", label: "This outlet", scope: "outlet" },
    ],
  },
];

// Organization-wide: same regardless of which outlet is selected. Not a
// NavGroup[] — rendered as one flat, always-visible list (there are few
// enough items that a collapsible accordion would just be one more click
// for no reason), not mixed into the per-outlet accordion above.
export const OWNER_ORG_NAV: NavItem[] = [
  { href: "/owner/team",                    label: "Team & outlets",   scope: "org" },
  // Creating/editing accounts and marking each shared-vs-outlet-specific is
  // organization-wide config (see owner/accounts/manage) — distinct from
  // the day-to-day balance overview at OWNER_NAV's outlet-scoped "Accounts"
  // (/owner/accounts), which only shows what's relevant to the selected
  // outlet. Longer href wins ties in scopeFor/titleFor's prefix match, so
  // this correctly overrides the shorter outlet-scoped entry for anything
  // under /owner/accounts/manage specifically.
  { href: "/owner/accounts/manage",         label: "Manage accounts",  scope: "org" },
  { href: "/owner/settings/channels",       label: "Sales channels",   scope: "org" },
  { href: "/owner/settings/pricing",        label: "Pricing & promos", scope: "org" },
  { href: "/owner/settings/menu-mapping",   label: "Menu mapping",     scope: "org" },
  { href: "/owner/settings/account-access", label: "Account access",  scope: "org" },
];

// True when pathname is exactly href or is a sub-route under it (requires a
// "/" boundary so "/owner/stock-in" never matches "/owner/stock-in-history").
function under(pathname: string, href: string): boolean {
  return pathname === href || pathname.startsWith(href + "/");
}

// Flattened all items from BOTH structures, longest-href-first so sub-routes
// resolve correctly — titleFor/scopeFor need to answer for every owner route
// regardless of which structure it's declared in.
const FLAT = [...OWNER_NAV.flatMap((g) => g.items), ...OWNER_ORG_NAV]
  .sort((a, b) => b.href.length - a.href.length);

export function scopeFor(pathname: string): "outlet" | "org" {
  const match = FLAT.find((n) => (n.href === "/owner" ? pathname === "/owner" : under(pathname, n.href)));
  return match?.scope ?? "outlet";
}

// Titles for sub-pages that aren't in the sidebar (reached via buttons/hubs).
const SUBPAGE_TITLES: Array<[string, string]> = [
  ["/owner/approvals", "Approvals"],
  ["/owner/reports",   "Reports"],
  ["/owner/more",      "More"],
  ["/owner/profile",   "Profile"],
  ["/owner/team/add-outlet",      "Add outlet"],
  ["/owner/settings/outlet",          "This outlet"],
  ["/owner/settings/channels",        "Sales channels"],
  ["/owner/settings/pricing",         "Pricing & promos"],
  ["/owner/settings/menu-mapping",    "Menu mapping"],
  ["/owner/settings/account-access",  "Account access"],
];

export function titleFor(pathname: string): string {
  const sub = SUBPAGE_TITLES.find(([href]) => under(pathname, href));
  if (sub) return sub[1];
  const match = FLAT.find((n) => (n.href === "/owner" ? pathname === "/owner" : under(pathname, n.href)));
  return match?.label ?? "Dashboard";
}

// Mobile bottom-tab entry points.
export interface MobileTab extends NavItem {
  icon: string;
}
export const OWNER_MOBILE_TABS: MobileTab[] = [
  { href: "/owner",           label: "Day",       icon: "⌂" },
  { href: "/owner/analytics", label: "Analytics", icon: "↗" },
  { href: "/owner/approvals", label: "Approvals", icon: "✓" },
  { href: "/owner/more",      label: "More",      icon: "⋯" },
];

// Map any owner route to the bottom tab that should stay highlighted on mobile.
const TAB_GROUPS: Array<{ tab: string; prefixes: string[] }> = [
  { tab: "/owner", prefixes: ["/owner/day"] },
  { tab: "/owner/approvals", prefixes: ["/owner/approvals", "/owner/stock-in", "/owner/closings"] },
  {
    tab: "/owner/more",
    prefixes: [
      "/owner/more", "/owner/profile", "/owner/sell-corrections", "/owner/accounts",
      "/owner/expenses", "/owner/other-income", "/owner/team", "/owner/analyst",
      "/owner/settings",
      "/owner/reports", "/owner/stock", "/owner/sales", "/owner/sell-history",
      "/owner/stock-in-history", "/owner/settlements", "/owner/pnl", "/owner/packaging",
      "/owner/fryer-oil",
    ],
  },
  // Day tab matches /owner exactly and Analytics tab matches /owner/analytics —
  // both caught by the exact-match check and fallback below.
];

export function mobileTabFor(pathname: string): string {
  if (pathname === "/owner") return "/owner";
  for (const g of TAB_GROUPS) {
    if (g.prefixes.some((p) => under(pathname, p))) return g.tab;
  }
  return "/owner/analytics";
}

// Which accordion group contains the active route — used to auto-open it.
// OWNER_ORG_NAV isn't an accordion (always visible), so it has no group to open.
export function activeGroupFor(pathname: string): string | null {
  for (const g of OWNER_NAV) {
    if (g.items.some((n) => (n.href === "/owner" ? false : under(pathname, n.href)))) {
      return g.group;
    }
  }
  return null;
}

// Whether the active route lives in the organization-wide block — the
// sidebar uses this to highlight that section's own active state separately
// from the per-outlet accordion above it.
export function isOrgRoute(pathname: string): boolean {
  return OWNER_ORG_NAV.some((n) => under(pathname, n.href));
}
