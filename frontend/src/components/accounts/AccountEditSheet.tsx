"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { today } from "@/lib/format";
import { BottomSheet } from "@/components/BottomSheet";
import type { AccountType, FinancialAccount } from "@/lib/types";

const ACCOUNT_TYPES: { value: AccountType; label: string }[] = [
  { value: "CASH", label: "Cash" },
  { value: "MOBILE_WALLET", label: "Mobile Wallet" },
  { value: "BANK", label: "Bank" },
  { value: "SALES_CHANNEL", label: "Sales Channel Holding" },
  { value: "SUPPLIER_CREDIT", label: "Supplier Credit" },
];

// Add/edit form for a FinancialAccount, shared between the organization-wide
// Manage accounts page (where a new account can be marked shared-across-every-
// outlet or pinned to one specific outlet — `allowShareScope`) and the
// per-outlet Accounts page's own "manage this outlet's accounts" section
// (where a new account is always created for `defaultOutlet`, no picker —
// shared accounts are an organization-wide concept, not something to spawn
// from inside one outlet's screen).
export function AccountEditSheet({
  open,
  onClose,
  editingAccount,
  defaultOutlet,
  allowShareScope,
  outlets,
  onSaved,
}: {
  open: boolean;
  onClose: () => void;
  editingAccount: FinancialAccount | null;
  defaultOutlet: number | null;
  allowShareScope: boolean;
  outlets: { id: number; name: string }[];
  onSaved: () => void;
}) {
  const [type, setType] = useState<AccountType>("CASH");
  const [name, setName] = useState("");
  const [provider, setProvider] = useState("");
  const [opening, setOpening] = useState("0");
  const [openingDate, setOpeningDate] = useState(today());
  const [acceptsPayments, setAcceptsPayments] = useState(false);
  const [shareScope, setShareScope] = useState<"THIS_OUTLET" | "SHARED">("THIS_OUTLET");
  const [targetOutlet, setTargetOutlet] = useState<number | null>(defaultOutlet);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const acceptsPaymentsEligible = type === "BANK" || type === "MOBILE_WALLET";

  useEffect(() => {
    if (!open) return;
    if (editingAccount) {
      setType(editingAccount.account_type as AccountType);
      setName(editingAccount.name);
      setProvider(editingAccount.provider);
      setOpening(editingAccount.opening_balance);
      setOpeningDate(editingAccount.opening_balance_date);
      setAcceptsPayments(editingAccount.accepts_customer_payments);
      setShareScope(editingAccount.outlet === null ? "SHARED" : "THIS_OUTLET");
      setTargetOutlet(editingAccount.outlet ?? defaultOutlet);
    } else {
      setType("CASH");
      setName("");
      setProvider("");
      setOpening("0");
      setOpeningDate(today());
      setAcceptsPayments(false);
      setShareScope("THIS_OUTLET");
      setTargetOutlet(defaultOutlet);
    }
    setError(null);
  }, [open, editingAccount, defaultOutlet]);

  async function save() {
    if (!name.trim()) { setError("Account name is required."); return; }
    const resolvedOutlet = allowShareScope ? (shareScope === "SHARED" ? null : targetOutlet) : defaultOutlet;
    if (!editingAccount && !resolvedOutlet && shareScope !== "SHARED") {
      setError("No outlet found for your organization yet.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const body = {
        account_type: type,
        name: name.trim(),
        provider: provider.trim(),
        opening_balance: opening || "0",
        opening_balance_date: openingDate,
        outlet: resolvedOutlet,
        accepts_customer_payments: acceptsPaymentsEligible && acceptsPayments,
      };
      if (editingAccount) {
        await api(`/financial-accounts/${editingAccount.id}/`, { method: "PATCH", body: JSON.stringify(body) });
      } else {
        await api("/financial-accounts/", { method: "POST", body: JSON.stringify(body) });
      }
      onSaved();
      onClose();
    } catch {
      setError("Could not save account.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <BottomSheet open={open} onClose={onClose}>
      <div className="flex flex-col gap-4 px-5 pb-6">
        <p className="font-display text-[16px] font-bold text-ink">
          {editingAccount ? `Editing: ${editingAccount.name}` : "Add account"}
        </p>
        {editingAccount && (
          <p className="-mt-1 text-xs text-ink-soft">
            Changing the opening balance will shift the current balance by the same amount.
            Transactions are not affected.
          </p>
        )}
        <label className="flex flex-col gap-1.5">
          <span className="field-label">Account type</span>
          <select
            className="field-input"
            value={type}
            onChange={(e) => {
              const next = e.target.value as AccountType;
              setType(next);
              if (next !== "BANK" && next !== "MOBILE_WALLET") setAcceptsPayments(false);
            }}
          >
            {ACCOUNT_TYPES.map((t) => (
              <option key={t.value} value={t.value}>{t.label}</option>
            ))}
          </select>
        </label>
        {allowShareScope && (
          <div className="flex flex-col gap-1.5">
            <span className="field-label">Which outlets can use this account?</span>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setShareScope("THIS_OUTLET")}
                className={`flex-1 rounded border px-2 py-1.5 font-mono text-[11px] ${
                  shareScope === "THIS_OUTLET"
                    ? "border-chrome bg-chrome/10 text-chrome"
                    : "border-[#d8cdb0] text-ink-soft"
                }`}
              >
                One outlet only
              </button>
              <button
                type="button"
                onClick={() => setShareScope("SHARED")}
                className={`flex-1 rounded border px-2 py-1.5 font-mono text-[11px] ${
                  shareScope === "SHARED"
                    ? "border-chrome bg-chrome/10 text-chrome"
                    : "border-[#d8cdb0] text-ink-soft"
                }`}
              >
                Shared across outlets
              </button>
            </div>
            {shareScope === "THIS_OUTLET" ? (
              <select
                className="field-input"
                value={targetOutlet ?? ""}
                onChange={(e) => setTargetOutlet(Number(e.target.value))}
              >
                {outlets.map((o) => (
                  <option key={o.id} value={o.id}>{o.name}</option>
                ))}
              </select>
            ) : (
              <span className="font-mono text-[10px] text-ink-soft">
                Visible and usable from every outlet in your organization — e.g. one shared bank account.
              </span>
            )}
          </div>
        )}
        {acceptsPaymentsEligible && (
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={acceptsPayments}
              onChange={(e) => setAcceptsPayments(e.target.checked)}
            />
            <span className="text-xs text-ink">
              Accepts customer payments
              <span className="block font-mono text-[10px] text-ink-soft">
                Offered on the day-closing Payments screen
              </span>
            </span>
          </label>
        )}
        <label className="flex flex-col gap-1.5">
          <span className="field-label">Account name</span>
          <input
            className="field-input"
            placeholder="e.g. Shop Cash, bKash Merchant"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1.5">
          <span className="field-label">Provider (optional)</span>
          <input
            className="field-input"
            placeholder="e.g. bKash, DBBL, CP/NKG"
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1.5">
          <span className="field-label">Opening balance (৳)</span>
          <input
            className="field-input"
            type="number"
            min="0"
            value={opening}
            onChange={(e) => setOpening(e.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1.5">
          <span className="field-label">Opening balance date</span>
          <input
            type="date"
            className="field-input"
            value={openingDate}
            onChange={(e) => setOpeningDate(e.target.value)}
          />
        </label>
        {error && <p className="font-mono text-[11px] text-chili-deep">{error}</p>}
        <div className="flex gap-2">
          <button className="btn btn-primary flex-1" disabled={saving} onClick={save}>
            {saving ? "Saving…" : editingAccount ? "Save changes" : "Add account"}
          </button>
          <button className="btn btn-ghost flex-1" disabled={saving} onClick={onClose}>Cancel</button>
        </div>
      </div>
    </BottomSheet>
  );
}
