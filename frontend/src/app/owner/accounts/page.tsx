"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useOwnerOutlet } from "@/lib/ownerOutlet";
import { bdt, shortDate } from "@/lib/format";
import { ACCOUNT_TYPE_COLOR, ACCOUNT_TYPE_ICON, ACCOUNT_TYPE_LABELS, ACCOUNT_TYPE_ORDER, BALANCE_COLOR } from "@/lib/accountTypes";
import { MoveMoneySheet } from "@/components/MoveMoneySheet";
import { Snackbar } from "@/components/Snackbar";
import TransactionCard from "@/components/TransactionCard";
import { AccountEditSheet } from "@/components/accounts/AccountEditSheet";
import { AccountManageRows, type Handlers } from "@/components/accounts/AccountManageRows";
import type { AccountTransaction, AccountType, FinancialAccount, Paginated } from "@/lib/types";

// Fixed-size preview, not paginated — "View all →" is the way to browse
// further; this is just the most recent handful at a glance.
const RECENT_LIMIT = 10;

export default function AccountsPage() {
  const { selectedOutlet, outlets } = useOwnerOutlet();
  const outlet = selectedOutlet?.id;
  const multiOutlet = outlets.length > 1;
  const [accounts, setAccounts] = useState<FinancialAccount[]>([]);
  const [recent, setRecent] = useState<AccountTransaction[]>([]);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  // Single global toggle, not per-category — tapping the total balance
  // reveals every account's own balance underneath it. Mobile-only: on
  // `sm:` and up the cards always show regardless of this.
  const [accountsExpanded, setAccountsExpanded] = useState(false);

  // Managing this outlet's OWN accounts (Owner Cash, Shop Cash, Supplier
  // Credit, channel holding accounts, plus any custom account created just
  // for this outlet) — separate sheet/state from the read-only balance
  // cards above. Shared accounts aren't editable from here; they're
  // organization-wide config, see Manage accounts.
  const [manageSheetOpen, setManageSheetOpen] = useState(false);
  const [editingAccount, setEditingAccount] = useState<FinancialAccount | null>(null);
  const [manageError, setManageError] = useState<string | null>(null);
  const [deleteConfirm, setDeleteConfirm] = useState<number | null>(null);
  // Hidden by default — this is a deliberate drill-down from Quick actions,
  // not something that should greet the owner every time they open Accounts.
  const [manageSectionOpen, setManageSectionOpen] = useState(false);

  async function loadAccounts() {
    if (!outlet) return;
    // Shared accounts + this outlet's own only — every OTHER outlet's own
    // accounts are excluded, so the hero total below only ever reflects
    // money relevant to the outlet currently selected. Creating/editing
    // accounts (including marking one shared vs. outlet-specific) is a
    // separate, organization-wide screen — see Manage accounts.
    const d = await api<Paginated<FinancialAccount>>(`/financial-accounts/?is_active=all&outlet=${outlet}`);
    setAccounts(d.results);
  }

  async function loadRecent() {
    if (!outlet) return;
    const d = await api<Paginated<AccountTransaction>>(
      `/account-transactions/?page_size=${RECENT_LIMIT}&outlet=${outlet}`
    );
    setRecent(d.results);
  }

  useEffect(() => {
    loadAccounts();
    loadRecent();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [outlet]);

  const activeAccounts = useMemo(() => accounts.filter((a) => a.is_active), [accounts]);
  const totalBalance = useMemo(
    () => activeAccounts.reduce((s, a) => s + Number(a.current_balance), 0),
    [activeAccounts]
  );

  function showToast(text: string) {
    setToast(null);
    setTimeout(() => setToast(text), 50);
  }

  function handleMoveDone(message: string) {
    showToast(message);
    loadAccounts();
    loadRecent();
  }

  function startEdit(a: FinancialAccount) {
    setEditingAccount(a);
    setManageError(null);
    setManageSheetOpen(true);
  }

  function openAddSheet() {
    setEditingAccount(null);
    setManageError(null);
    setManageSheetOpen(true);
  }

  function closeManageSheet() {
    setManageSheetOpen(false);
    setEditingAccount(null);
  }

  async function deleteAccount(id: number) {
    try {
      await api(`/financial-accounts/${id}/`, { method: "DELETE" });
      setDeleteConfirm(null);
      await loadAccounts();
    } catch {
      setManageError("Cannot delete — account has transactions linked to it.");
      setDeleteConfirm(null);
    }
  }

  async function toggleActive(a: FinancialAccount) {
    try {
      await api(`/financial-accounts/${a.id}/`, { method: "PATCH", body: JSON.stringify({ is_active: !a.is_active }) });
      await loadAccounts();
    } catch {
      setManageError("Could not update account.");
    }
  }

  async function setPrimaryCash(a: FinancialAccount) {
    try {
      await api(`/financial-accounts/${a.id}/`, { method: "PATCH", body: JSON.stringify({ is_primary_cash: true }) });
      await loadAccounts();
    } catch {
      setManageError("Could not set primary cash account.");
    }
  }

  async function toggleAcceptsPayments(a: FinancialAccount) {
    try {
      await api(`/financial-accounts/${a.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ accepts_customer_payments: !a.accepts_customer_payments }),
      });
      await loadAccounts();
    } catch {
      setManageError("Could not update account.");
    }
  }

  const manageHandlers: Handlers = {
    onEdit: startEdit,
    onToggleActive: toggleActive,
    onSetPrimary: setPrimaryCash,
    onToggleAcceptsPayments: toggleAcceptsPayments,
    onDelete: deleteAccount,
    deleteConfirm,
    setDeleteConfirm,
  };

  // Accounts assigned to THIS outlet specifically — excludes shared ones,
  // which `accounts` also includes for the balance view above. Managing
  // accounts from this page only ever touches this outlet's own accounts.
  const ownAccounts = useMemo(() => accounts.filter((a) => a.outlet === outlet), [accounts, outlet]);

  return (
    <div className="flex flex-col gap-6">

      {/* ── Hero: total balance — tap to expand/collapse every account below ── */}
      <button type="button" onClick={() => setAccountsExpanded((v) => !v)} className="ticket w-full text-left">
        <p className="font-mono text-[10px] uppercase tracking-widest text-ink-soft">
          {multiOutlet ? `Total for ${selectedOutlet?.name ?? "this outlet"}` : "Total across all accounts"}
        </p>
        <p className={`mt-1.5 font-display text-[34px] font-bold leading-none ${BALANCE_COLOR(totalBalance)}`}>
          {bdt(totalBalance)}
        </p>
        {multiOutlet && (
          <p className="mt-1 font-mono text-[10px] text-ink-soft/70">
            Shared accounts + accounts specific to this outlet
          </p>
        )}
        <p className="mt-2 font-mono text-[11px] text-ink-soft">
          {activeAccounts.length} active account{activeAccounts.length === 1 ? "" : "s"}
        </p>
        {/* A clearly separate, colored, chevron-led row reads as a control —
            the earlier small grey inline hint didn't look clickable at all. */}
        <div className="mt-3 flex items-center gap-1.5 border-t border-dotted border-[#d8cdb0] pt-2.5 font-mono text-[11px] font-semibold text-chrome-soft sm:hidden">
          <span>{accountsExpanded ? "Hide accounts" : "Show accounts"}</span>
          <span className="text-[13px] leading-none">{accountsExpanded ? "▴" : "▾"}</span>
        </div>
      </button>

      {/* ── Account cards grouped by type — one global expand/collapse on mobile ──
          Hidden (not just empty) on mobile when collapsed — a `flex` section with
          every child `hidden` still has zero height, but the parent's `gap-6` still
          counts it as a sibling, doubling up the space above and below it. */}
      <section className={`${accountsExpanded ? "flex" : "hidden"} sm:flex flex-col gap-4`}>
        {ACCOUNT_TYPE_ORDER.map((type) => (
          <CategorySection
            key={type}
            type={type}
            accounts={activeAccounts.filter((a) => a.account_type === type)}
            open={accountsExpanded}
            showScopeTag={multiOutlet}
          />
        ))}
      </section>

      {/* ── Quick actions ── */}
      <section className="flex flex-col gap-3">
        <h2 className="font-mono text-[11px] uppercase tracking-widest text-ink-soft/60">Quick actions</h2>
        <div className="grid grid-cols-2 gap-3">
          {/* text-left overrides the browser's default centered text-align
              on <button> — without it, this tile's content centers while
              the <Link> tile below (an <a>, no such default) stays left,
              making the two look asymmetrical despite identical classes. */}
          <button onClick={() => setSheetOpen(true)} className="tile text-left">
            <span className="n">💰↔️</span>
            <span className="l">Move money</span>
          </button>
          {/* Toggles the outlet-specific section below — deliberately NOT a
              link to the organization-wide Manage accounts page (that's
              shared + custom accounts only; see the tile after this one). */}
          <button onClick={() => setManageSectionOpen((v) => !v)} className="tile text-left">
            <span className="n">🗂️</span>
            <span className="l">{manageSectionOpen ? "Hide outlet accounts" : "Manage outlet accounts"}</span>
          </button>
          <Link href="/owner/accounts/manage" className="tile text-left">
            <span className="n">🏢</span>
            <span className="l">Shared & custom accounts</span>
          </Link>
        </div>
      </section>

      {/* ── Manage this outlet's own accounts — Owner Cash, Shop Cash, Supplier
          Credit, channel holding accounts, and any custom account created just
          for this outlet. Shared accounts aren't editable here — those are
          organization-wide config, see "Shared & custom accounts" above.
          Hidden until the "Manage outlet accounts" quick action is tapped —
          this is a drill-down, not something to greet the owner by default. ── */}
      {manageSectionOpen && (
        <section className="flex flex-col gap-3">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="font-mono text-[11px] uppercase tracking-widest text-ink-soft/60">
                Manage {multiOutlet ? `${selectedOutlet?.name ?? "this outlet"}'s` : "this outlet's"} accounts
              </h2>
              <p className="font-mono text-[10px] text-ink-soft/70">
                Only accounts assigned to this outlet — shared accounts are managed separately
              </p>
            </div>
            <button
              onClick={openAddSheet}
              className="shrink-0 rounded-lg border border-chrome/40 bg-chrome/5 px-3 py-1.5 font-mono text-[11px] text-chrome hover:bg-chrome/10"
            >
              + Add account
            </button>
          </div>
          {ownAccounts.length === 0 ? (
            <p className="rounded-lg border border-[#d8cdb0] bg-[#fffdf7] px-4 py-6 text-center font-mono text-xs text-ink-soft">
              No accounts assigned to this outlet yet.
            </p>
          ) : (
            <AccountManageRows accounts={ownAccounts} handlers={manageHandlers} />
          )}
          {manageError && <p className="font-mono text-[11px] text-chili-deep">{manageError}</p>}
        </section>
      )}

      {/* ── Recent activity ── */}
      <section className="flex flex-col gap-3">
        <div className="flex items-baseline justify-between">
          <h2 className="font-mono text-[11px] uppercase tracking-widest text-ink-soft/60">Recent activity</h2>
          <Link href="/owner/accounts/transactions" className="font-mono text-[11px] text-chrome-soft hover:underline">
            View all →
          </Link>
        </div>
        <div className="flex flex-col gap-2.5">
          {recent.map((t) => (
            <TransactionCard key={t.id} t={t} />
          ))}
          {recent.length === 0 && (
            <p className="rounded-lg border border-[#d8cdb0] bg-[#fffdf7] px-4 py-6 text-center font-mono text-xs text-ink-soft">
              No activity yet.
            </p>
          )}
        </div>
      </section>

      <MoveMoneySheet
        open={sheetOpen}
        onClose={() => setSheetOpen(false)}
        accounts={accounts}
        onDone={handleMoveDone}
      />
      <AccountEditSheet
        open={manageSheetOpen}
        onClose={closeManageSheet}
        editingAccount={editingAccount}
        defaultOutlet={outlet ?? null}
        allowShareScope={false}
        outlets={outlets}
        onSaved={loadAccounts}
      />
      {toast && <Snackbar key={toast + Date.now()} text={toast} onDone={() => setToast(null)} />}
    </div>
  );
}

// Grouped by account type, like before. `open` is one shared toggle owned
// by the page (driven by tapping the total-balance hero), not a per-category
// state — collapsing categories independently was confusing. When closed on
// mobile the whole section hides, header included — a category label with
// nothing under it just looked broken. Desktop (`sm:` and up) always shows
// everything regardless of `open`.
function CategorySection({
  type, accounts, open, showScopeTag,
}: {
  type: AccountType;
  accounts: FinancialAccount[];
  open: boolean;
  // Only shown once there's more than one outlet to distinguish between —
  // a single-outlet org has nothing to disambiguate, every account is
  // trivially "this outlet's."
  showScopeTag: boolean;
}) {
  if (accounts.length === 0) return null;

  return (
    <div className={`${open ? "flex" : "hidden"} sm:flex flex-col gap-2`}>
      <h3 className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-widest text-ink-soft">
        <span>{ACCOUNT_TYPE_ICON[type]}</span>
        <span>{ACCOUNT_TYPE_LABELS[type]}</span>
      </h3>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {accounts.map((a) => {
          const bal = Number(a.current_balance);
          return (
            <Link
              key={a.id}
              href={`/owner/accounts/${a.id}`}
              className={`rounded-lg border-2 px-4 py-3 flex flex-col gap-1 hover:brightness-95 transition ${ACCOUNT_TYPE_COLOR[a.account_type] ?? "border-[#d8cdb0]"}`}
            >
              <div className="flex items-center gap-2">
                <span className="font-display text-[15px] font-bold text-ink">{a.name}</span>
                {a.is_primary_cash && (
                  <span className="rounded bg-chrome/15 px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wide text-chrome">
                    primary
                  </span>
                )}
                {showScopeTag && (
                  <span className="rounded border border-[#d8cdb0] px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wide text-ink-soft">
                    {a.outlet_name ?? "Shared"}
                  </span>
                )}
                {a.provider && (
                  <span className="ml-auto font-mono text-[10px] text-ink-soft">{a.provider}</span>
                )}
              </div>
              <div className={`font-mono text-[22px] font-bold ${BALANCE_COLOR(bal)}`}>
                {bdt(bal)}
              </div>
              <div className="font-mono text-[10px] text-ink-soft">
                Opening {bdt(a.opening_balance)} · from {shortDate(a.opening_balance_date)}
              </div>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
