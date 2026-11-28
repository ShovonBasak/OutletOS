"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useOwnerOutlet } from "@/lib/ownerOutlet";
import { AccountEditSheet } from "@/components/accounts/AccountEditSheet";
import { AccountGroupSection, type Handlers } from "@/components/accounts/AccountManageRows";
import type { FinancialAccount, Paginated } from "@/lib/types";

export default function ManageAccountsPage() {
  const [accounts, setAccounts] = useState<FinancialAccount[]>([]);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [editingAccount, setEditingAccount] = useState<FinancialAccount | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [deleteConfirm, setDeleteConfirm] = useState<number | null>(null);
  const { outlets, selectedOutlet } = useOwnerOutlet();
  const outletId = selectedOutlet?.id ?? null;
  const multiOutlet = outlets.length > 1;

  function startEdit(a: FinancialAccount) {
    setEditingAccount(a);
    setError(null);
    setSheetOpen(true);
  }

  function openAddSheet() {
    setEditingAccount(null);
    setError(null);
    setSheetOpen(true);
  }

  function closeSheet() {
    setSheetOpen(false);
    setEditingAccount(null);
  }

  async function loadAccounts() {
    // Deliberately unfiltered by outlet — this is the organization-wide
    // management screen (create/edit/deactivate/delete, and classify each
    // account shared-vs-outlet-specific). The outlet-scoped balance view
    // that only shows what's relevant to one outlet lives at /owner/accounts
    // instead. Filtering down to the manageable subset happens below, once
    // loaded — the mandatory per-outlet accounts (is_protected) are managed
    // from each outlet's own Accounts page, not here.
    const d = await api<Paginated<FinancialAccount>>("/financial-accounts/?is_active=all");
    setAccounts(d.results);
  }

  async function deleteAccount(id: number) {
    try {
      await api(`/financial-accounts/${id}/`, { method: "DELETE" });
      setDeleteConfirm(null);
      await loadAccounts();
    } catch {
      setError("Cannot delete — account has transactions linked to it.");
      setDeleteConfirm(null);
    }
  }

  async function toggleActive(a: FinancialAccount) {
    try {
      await api(`/financial-accounts/${a.id}/`, { method: "PATCH", body: JSON.stringify({ is_active: !a.is_active }) });
      await loadAccounts();
    } catch {
      setError("Could not update account.");
    }
  }

  async function setPrimaryCash(a: FinancialAccount) {
    try {
      await api(`/financial-accounts/${a.id}/`, { method: "PATCH", body: JSON.stringify({ is_primary_cash: true }) });
      await loadAccounts();
    } catch {
      setError("Could not set primary cash account.");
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
      setError("Could not update account.");
    }
  }

  useEffect(() => {
    loadAccounts();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handlers: Handlers = {
    onEdit: startEdit,
    onToggleActive: toggleActive,
    onSetPrimary: setPrimaryCash,
    onToggleAcceptsPayments: toggleAcceptsPayments,
    onDelete: deleteAccount,
    deleteConfirm,
    setDeleteConfirm,
  };

  // The mandatory per-outlet accounts (Owner Cash, Shop Cash, CP Supplier
  // Credit, each channel's holding account — see finance.services.
  // seed_default_accounts_for_outlet) are auto-created the moment an outlet
  // exists and can't be deleted (is_protected). Listing them here, grouped
  // by outlet, just duplicated what each outlet's own Accounts page already
  // manages — so this organization-wide screen is for the two kinds of
  // account an owner actually has to set up by hand: accounts shared across
  // every outlet (a bank account), and any other custom account they've
  // created themselves (protected ones are never custom).
  const manageableAccounts = useMemo(
    () => accounts.filter((a) => a.outlet === null || !a.is_protected),
    [accounts]
  );

  // Single-outlet org: one flat list, same as before splitting this feature
  // out — grouping would just be one group with a redundant header. Once
  // there's more than one outlet, "where does this account live" becomes
  // the primary question, so it's split into its own section per outlet
  // (plus one for Shared) instead of a per-row "Outlet" column.
  const groups = useMemo(() => {
    if (!multiOutlet) {
      return [{ key: "all", icon: "", title: "All accounts", caption: undefined as string | undefined, accounts: manageableAccounts }];
    }
    const shared = manageableAccounts.filter((a) => a.outlet === null);
    const perOutlet = outlets.map((o) => ({
      key: String(o.id),
      icon: "📍",
      title: o.name,
      caption: "Custom accounts created just for this outlet",
      accounts: manageableAccounts.filter((a) => a.outlet === o.id),
    }));
    const sharedGroup = {
      key: "shared",
      icon: "🏢",
      title: "Shared across all outlets",
      caption: "Visible and usable from every outlet — e.g. one shared bank account",
      accounts: shared,
    };
    return [sharedGroup, ...perOutlet];
  }, [manageableAccounts, outlets, multiOutlet]);

  const noAccountsAtAll = manageableAccounts.length === 0;

  return (
    <div className="flex flex-col gap-6">
      <Link href="/owner/accounts" className="self-start font-mono text-[11px] text-ink-soft">
        ‹ Back to Accounts
      </Link>

      <div className="flex items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl font-bold">Manage accounts</h1>
          <p className="text-xs text-ink-soft">
            Shared accounts and any custom accounts you've created — add, edit, deactivate, or mark
            one shared across every outlet vs. limited to just one. The required per-outlet tills
            (Owner Cash, Shop Cash, Supplier Credit, channel holding accounts) are set up
            automatically and managed from each outlet's own Accounts page instead.
          </p>
        </div>
        <button
          onClick={openAddSheet}
          className="shrink-0 rounded-lg border border-chrome/40 bg-chrome/5 px-3 py-1.5 font-mono text-[11px] text-chrome hover:bg-chrome/10"
        >
          + Add account
        </button>
      </div>

      <div className="flex flex-col gap-6">
        {noAccountsAtAll && (
          <p className="py-6 text-center font-mono text-xs text-ink-soft">
            No shared or custom accounts yet.
          </p>
        )}
        {groups.map((g) => (
          <AccountGroupSection
            key={g.key}
            icon={g.icon}
            title={g.title}
            caption={g.caption}
            accounts={g.accounts}
            handlers={handlers}
          />
        ))}
        {error && <p className="font-mono text-[11px] text-chili-deep">{error}</p>}
      </div>

      <AccountEditSheet
        open={sheetOpen}
        onClose={closeSheet}
        editingAccount={editingAccount}
        defaultOutlet={outletId}
        allowShareScope={multiOutlet}
        outlets={outlets}
        onSaved={loadAccounts}
      />
    </div>
  );
}
