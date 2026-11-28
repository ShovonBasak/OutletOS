"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { bdt2, shortDate } from "@/lib/format";
import type { Paginated, SubscriptionInvoice, SubscriptionInvoiceStatus } from "@/lib/types";

function periodLabel(periodStart: string): string {
  const d = new Date(periodStart);
  return d.toLocaleDateString("en-US", { month: "long", year: "numeric" });
}

export default function BillingPage() {
  const [invoices, setInvoices] = useState<SubscriptionInvoice[]>([]);
  const [filter, setFilter] = useState<SubscriptionInvoiceStatus | "ALL">("PENDING");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);

  async function load(status: SubscriptionInvoiceStatus | "ALL") {
    setLoading(true);
    try {
      const qs = status === "ALL" ? "" : `?status=${status}`;
      const data = await api<Paginated<SubscriptionInvoice>>(`/subscription-invoices/${qs}`);
      setInvoices(data.results);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load(filter);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter]);

  async function markPaid(id: number) {
    setBusyId(id);
    try {
      await api(`/subscription-invoices/${id}/mark-paid/`, { method: "POST" });
      await load(filter);
    } finally {
      setBusyId(null);
    }
  }

  const pendingTotal = invoices
    .filter((inv) => inv.status === "PENDING")
    .reduce((sum, inv) => sum + Number(inv.amount), 0);

  return (
    <div className="flex flex-col gap-4">
      <p className="font-mono text-[11px] text-ink-soft">
        Metered per active outlet, billed monthly. Payment is collected manually
        (bKash / bank transfer) outside the app — mark an invoice paid once received.
      </p>

      {filter === "PENDING" && !loading && invoices.length > 0 && (
        <div className="ticket p-4">
          <div className="font-mono text-[10px] uppercase tracking-widest text-ink-soft/60">
            Outstanding
          </div>
          <div className="font-display text-xl font-bold text-ink">{bdt2(pendingTotal)}</div>
        </div>
      )}

      <div className="flex gap-2">
        {(["PENDING", "PAID", "ALL"] as const).map((s) => (
          <button
            key={s}
            onClick={() => setFilter(s)}
            className={`rounded-full px-3 py-1 font-mono text-[10px] uppercase tracking-widest ${
              filter === s ? "bg-chrome text-paper" : "border border-[#d8cdb0] text-ink-soft"
            }`}
          >
            {s === "ALL" ? "All" : s === "PENDING" ? "Pending" : "Paid"}
          </button>
        ))}
      </div>

      {loading ? (
        <p className="font-mono text-[11px] text-ink-soft">Loading…</p>
      ) : invoices.length === 0 ? (
        <div className="ticket">
          <p className="font-mono text-xs text-ink-soft">Nothing here.</p>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          {invoices.map((inv) => (
            <div key={inv.id} className="ticket flex flex-col gap-2 p-4">
              <div className="flex items-center justify-between">
                <span className="font-display text-[14px] font-bold text-ink">
                  {inv.organization_name}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 font-mono text-[9px] font-medium uppercase tracking-widest ${
                    inv.status === "PAID"
                      ? "border border-green/20 bg-green/10 text-green"
                      : "border border-gold/30 bg-gold/10 text-gold-deep"
                  }`}
                >
                  {inv.status === "PAID" ? "Paid" : "Pending"}
                </span>
              </div>
              <div className="font-mono text-[11px] text-ink-soft">
                {periodLabel(inv.period_start)} · {inv.outlet_count} outlet{inv.outlet_count === 1 ? "" : "s"} ×{" "}
                {bdt2(inv.price_per_outlet)}
              </div>
              <div className="font-mono text-base font-bold text-ink">{bdt2(inv.amount)}</div>
              {inv.status === "PAID" ? (
                <div className="font-mono text-[10px] text-ink-soft">
                  Marked paid {inv.paid_at ? shortDate(inv.paid_at) : ""}
                  {inv.marked_paid_by_name ? ` by ${inv.marked_paid_by_name}` : ""}
                </div>
              ) : (
                <button
                  className="btn btn-primary self-start"
                  disabled={busyId === inv.id}
                  onClick={() => markPaid(inv.id)}
                >
                  {busyId === inv.id ? "Saving…" : "Mark paid"}
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
