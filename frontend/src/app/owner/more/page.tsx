"use client";

import Link from "next/link";

// This outlet — changes when the outlet switcher (the second header row,
// shown once an org has more than one outlet) is switched.
const OUTLET_TILES = [
  { href: "/owner/reports",         icon: "📊", label: "Reports" },
  { href: "/owner/analyst",         icon: "📦", label: "Order planner" },
  // Balance overview / recent activity / move money for shared accounts +
  // this outlet's own — classifying/creating accounts is the org-wide
  // "Manage accounts" tile below instead.
  { href: "/owner/accounts",        icon: "⇌",  label: "Accounts" },
  { href: "/owner/expenses",        icon: "৳",  label: "Expenses" },
  { href: "/owner/other-income",    icon: "+৳", label: "Other income" },
  { href: "/owner/settings/outlet", icon: "🏪", label: "This outlet" },
];

// Organization-wide — same regardless of which outlet is selected. Kept
// visually separate below, same split as the desktop sidebar's own
// "Organization" block (see app/owner/layout.tsx / app/owner/nav.ts).
const ORG_TILES = [
  { href: "/owner/team",                     icon: "◈", label: "Team & outlets" },
  { href: "/owner/accounts/manage",          icon: "🗂️", label: "Manage accounts" },
  { href: "/owner/settings/channels",        icon: "⇄", label: "Sales channels" },
  { href: "/owner/settings/pricing",         icon: "%", label: "Pricing & promos" },
  { href: "/owner/settings/menu-mapping",    icon: "⛓", label: "Menu mapping" },
  { href: "/owner/settings/account-access",  icon: "🔐", label: "Account access" },
];

function TileGrid({ tiles }: { tiles: { href: string; icon: string; label: string }[] }) {
  return (
    <div className="tilegrid">
      {tiles.map((t) => (
        <Link key={t.href} href={t.href} className="tile">
          <span className="n">{t.icon}</span>
          <span className="l">{t.label}</span>
        </Link>
      ))}
    </div>
  );
}

export default function MoreHub() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="font-display text-xl font-bold">More</h1>
        <p className="text-xs text-ink-soft">Reports, team & account settings</p>
      </div>

      <div className="flex flex-col gap-3">
        <h2 className="sec">This outlet</h2>
        <TileGrid tiles={OUTLET_TILES} />
      </div>

      {/* Tinted card, same purpose as the sidebar's gold-tinted "Organization"
          block on desktop — a visually different kind of section, not just
          another category, so it's never mistaken for outlet-specific. */}
      <div className="flex flex-col gap-3 rounded-xl border border-gold/25 bg-gold/[0.06] p-3.5">
        <div>
          <h2 className="font-display text-sm font-bold text-gold-deep">🏢 Organization</h2>
          <p className="font-mono text-[10px] text-ink-soft">
            Applies to every outlet — not just the one currently selected
          </p>
        </div>
        <TileGrid tiles={ORG_TILES} />
      </div>

      <Link href="/owner/profile" className="tile w-full flex-row items-center gap-3 text-left">
        <span className="n">◉</span>
        <span className="l">Profile &amp; password</span>
      </Link>
    </div>
  );
}
