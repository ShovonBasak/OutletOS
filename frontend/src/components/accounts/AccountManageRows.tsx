"use client";

import { bdt } from "@/lib/format";
import { ACCOUNT_TYPE_COLOR, ACCOUNT_TYPE_ICON, ACCOUNT_TYPE_LABELS, BALANCE_COLOR } from "@/lib/accountTypes";
import type { FinancialAccount } from "@/lib/types";

export type Handlers = {
  onEdit: (a: FinancialAccount) => void;
  onToggleActive: (a: FinancialAccount) => void;
  onSetPrimary: (a: FinancialAccount) => void;
  onToggleAcceptsPayments: (a: FinancialAccount) => void;
  onDelete: (id: number) => void;
  deleteConfirm: number | null;
  setDeleteConfirm: (id: number | null) => void;
};

// Mobile-card-list + desktop-table rendering for one list of accounts —
// shared between the organization-wide Manage accounts page (one block per
// outlet/shared group, see AccountGroupSection below) and the per-outlet
// Accounts page's "Manage this outlet's accounts" section (one flat list,
// no grouping needed since it's already scoped to a single outlet).
export function AccountManageRows({ accounts, handlers }: { accounts: FinancialAccount[]; handlers: Handlers }) {
  const { onEdit, onToggleActive, onSetPrimary, onToggleAcceptsPayments, onDelete, deleteConfirm, setDeleteConfirm } = handlers;
  if (accounts.length === 0) return null;

  return (
    <>
      {/* Mobile cards */}
      <div className="flex flex-col gap-3 sm:hidden">
        {accounts.map((a) => {
          const bal = Number(a.current_balance);
          return (
            <div
              key={a.id}
              className={`flex flex-col gap-2.5 rounded-lg border-2 px-4 py-3 ${ACCOUNT_TYPE_COLOR[a.account_type] ?? "border-[#d8cdb0]"} ${!a.is_active ? "opacity-60" : ""}`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex min-w-0 items-center gap-2">
                  <span className="text-base leading-none">{ACCOUNT_TYPE_ICON[a.account_type]}</span>
                  <div className="min-w-0">
                    <p className="font-display text-[15px] font-bold text-ink">{a.name}</p>
                    <p className="font-mono text-[10px] text-ink-soft">
                      {ACCOUNT_TYPE_LABELS[a.account_type]}{a.provider ? ` · ${a.provider}` : ""}
                    </p>
                  </div>
                </div>
                <p className={`shrink-0 font-mono text-[18px] font-bold ${BALANCE_COLOR(bal)}`}>
                  {bdt(bal)}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <span className={`font-mono text-[10px] px-2 py-0.5 rounded border ${
                  a.is_active
                    ? "border-leaf/40 bg-leaf/10 text-leaf-deep"
                    : "border-gold/60 bg-gold/10 text-gold-deep"
                }`}>
                  {a.is_active ? "Active" : "Inactive"}
                </span>
                {a.account_type === "CASH" && (
                  a.is_primary_cash ? (
                    <span className="font-mono text-[10px] px-2 py-0.5 rounded border border-chrome/40 bg-chrome/10 text-chrome">
                      ★ Primary
                    </span>
                  ) : (
                    <button
                      onClick={() => onSetPrimary(a)}
                      className="font-mono text-[10px] px-2 py-0.5 rounded border border-[#d8cdb0] text-ink-soft"
                      title="Use this account as the computed cash remainder in day closing"
                    >
                      Set primary
                    </button>
                  )
                )}
                {(a.account_type === "BANK" || a.account_type === "MOBILE_WALLET") && (
                  <button
                    onClick={() => onToggleAcceptsPayments(a)}
                    className={`font-mono text-[10px] px-2 py-0.5 rounded border ${
                      a.accepts_customer_payments
                        ? "border-leaf/40 bg-leaf/10 text-leaf-deep"
                        : "border-[#d8cdb0] text-ink-soft"
                    }`}
                    title="Offered on the day-closing Payments screen"
                  >
                    {a.accepts_customer_payments ? "✓ Accepts payments" : "Accepts payments?"}
                  </button>
                )}
                <span className="ml-auto font-mono text-[10px] text-ink-soft">
                  Opening {bdt(a.opening_balance)}
                </span>
              </div>

              <div className="flex items-center gap-4 border-t border-dotted border-[#d8cdb0] pt-2">
                <button onClick={() => onEdit(a)} className="font-mono text-[11px] text-gold-deep underline">
                  Edit
                </button>
                <button
                  onClick={() => onToggleActive(a)}
                  className={`font-mono text-[11px] underline ${a.is_active ? "text-chili" : "text-leaf-deep"}`}
                >
                  {a.is_active ? "Deactivate" : "Reactivate"}
                </button>
                {a.can_delete ? (
                  deleteConfirm === a.id ? (
                    <span className="ml-auto flex items-center gap-3">
                      <button className="font-mono text-[11px] font-bold text-chili-deep" onClick={() => onDelete(a.id)}>
                        Confirm delete
                      </button>
                      <button className="font-mono text-[11px] text-ink-soft" onClick={() => setDeleteConfirm(null)}>
                        Cancel
                      </button>
                    </span>
                  ) : (
                    <button
                      className="ml-auto font-mono text-[11px] text-chili opacity-60"
                      onClick={() => setDeleteConfirm(a.id)}
                    >
                      Delete
                    </button>
                  )
                ) : (
                  <span
                    className="ml-auto font-mono text-[10px] text-ink-soft/50"
                    title={a.is_protected ? "Core account — can't be deleted" : "In use — can't be deleted"}
                  >
                    🔒 Protected
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Desktop/tablet table */}
      <div className="hidden overflow-x-auto sm:block">
        <table className="datatable min-w-[600px]">
          <thead>
            <tr>
              <th>Name</th>
              <th>Type</th>
              <th>Provider</th>
              <th className="text-right">Opening</th>
              <th className="text-right">Balance</th>
              <th>Status</th>
              <th>Day-closing cash</th>
              <th>Accepts payments</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {accounts.map((a) => (
              <tr key={a.id} className={!a.is_active ? "opacity-60" : ""}>
                <td className="font-semibold">{a.name}</td>
                <td className="text-ink-soft capitalize">{a.account_type_display}</td>
                <td className="text-ink-soft">{a.provider || "—"}</td>
                <td className="text-right font-mono">{bdt(a.opening_balance)}</td>
                <td className={`text-right font-mono font-bold ${BALANCE_COLOR(Number(a.current_balance))}`}>
                  {bdt(a.current_balance)}
                </td>
                <td>
                  <span className={`font-mono text-[10px] px-2 py-0.5 rounded border ${
                    a.is_active
                      ? "border-leaf/40 bg-leaf/10 text-leaf-deep"
                      : "border-gold/60 bg-gold/10 text-gold-deep"
                  }`}>
                    {a.is_active ? "Active" : "Inactive"}
                  </span>
                </td>
                <td>
                  {a.account_type === "CASH" && (
                    a.is_primary_cash ? (
                      <span className="font-mono text-[10px] px-2 py-0.5 rounded border border-chrome/40 bg-chrome/10 text-chrome">
                        ★ Primary
                      </span>
                    ) : (
                      <button
                        onClick={() => onSetPrimary(a)}
                        className="font-mono text-[10px] px-2 py-0.5 rounded border border-[#d8cdb0] text-ink-soft hover:border-chrome/40 hover:text-chrome transition-colors"
                        title="Use this account as the computed cash remainder in day closing"
                      >
                        Set primary
                      </button>
                    )
                  )}
                </td>
                <td>
                  {(a.account_type === "BANK" || a.account_type === "MOBILE_WALLET") && (
                    <button
                      onClick={() => onToggleAcceptsPayments(a)}
                      className={`font-mono text-[10px] px-2 py-0.5 rounded border transition-colors ${
                        a.accepts_customer_payments
                          ? "border-leaf/40 bg-leaf/10 text-leaf-deep"
                          : "border-[#d8cdb0] text-ink-soft hover:border-leaf/40 hover:text-leaf-deep"
                      }`}
                      title="Offered on the day-closing Payments screen"
                    >
                      {a.accepts_customer_payments ? "✓ Yes" : "No"}
                    </button>
                  )}
                </td>
                <td>
                  <div className="flex items-center gap-3">
                    <button onClick={() => onEdit(a)} className="font-mono text-[11px] text-gold-deep underline">
                      Edit
                    </button>
                    <button
                      onClick={() => onToggleActive(a)}
                      className={`font-mono text-[11px] underline ${a.is_active ? "text-chili" : "text-leaf-deep"}`}
                    >
                      {a.is_active ? "Deactivate" : "Reactivate"}
                    </button>
                    {a.can_delete ? (
                      deleteConfirm === a.id ? (
                        <span className="flex items-center gap-1">
                          <button className="font-mono text-[10px] text-chili-deep font-bold" onClick={() => onDelete(a.id)}>
                            Confirm
                          </button>
                          <button className="font-mono text-[10px] text-ink-soft" onClick={() => setDeleteConfirm(null)}>
                            Cancel
                          </button>
                        </span>
                      ) : (
                        <button
                          className="font-mono text-[11px] text-chili opacity-40 hover:opacity-100"
                          onClick={() => setDeleteConfirm(a.id)}
                        >
                          ✕
                        </button>
                      )
                    ) : (
                      <span
                        className="font-mono text-[10px] text-ink-soft/50"
                        title={a.is_protected ? "Core account — can't be deleted" : "In use — can't be deleted"}
                      >
                        🔒
                      </span>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

// One group's worth of accounts — "Shared across all outlets" or one
// specific outlet's own custom accounts — rendered as its own visually
// separate block (header + AccountManageRows) rather than one flat list
// with an "Outlet" column. Used only by the organization-wide Manage
// accounts page; the per-outlet Accounts page renders AccountManageRows
// directly since it's already scoped to one outlet.
export function AccountGroupSection({
  icon,
  title,
  caption,
  accounts,
  handlers,
}: {
  icon: string;
  title: string;
  caption?: string;
  accounts: FinancialAccount[];
  handlers: Handlers;
}) {
  if (accounts.length === 0) return null;

  return (
    <div className="flex flex-col gap-3">
      <div>
        <h3 className="flex items-center gap-1.5 font-display text-sm font-bold text-ink">
          <span>{icon}</span>
          <span>{title}</span>
        </h3>
        {caption && <p className="font-mono text-[10px] text-ink-soft">{caption}</p>}
      </div>
      <AccountManageRows accounts={accounts} handlers={handlers} />
    </div>
  );
}
