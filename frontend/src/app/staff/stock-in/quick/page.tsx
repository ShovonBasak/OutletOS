"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { api, resolveOutlet } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useOperatingDay } from "@/lib/staffDay";
import { today } from "@/lib/format";
import AccountPicker from "@/components/AccountPicker";
import { Stepper } from "@/components/Stepper";
import type { FinancialAccountName, Ingredient, Paginated, StockInRecord } from "@/lib/types";

// Locked to this one group — deliberately no way to switch to any other
// ingredient here. Beverage deliveries are the case with no usable slip;
// everything else (CP Bangladesh's own products, other supplies) stays on
// the main Stock In flow, which keeps full slip/Excel/manual support.
const BEVERAGE_GROUP = "BEVERAGE";

interface RowState {
  qty: number;
  price: string;
  /** Once the staff member types into the price field directly, bumping qty
   * stops overwriting it — their figure sticks until they clear it themselves. */
  priceTouched: boolean;
}

function displayNameFor(ing: Ingredient): string {
  return ing.aliases?.find((a) => a.is_active)?.alias_text ?? ing.name;
}

function unitCostFor(ing: Ingredient): number | null {
  if (!ing.active_pack) return null;
  const n = parseFloat(ing.active_pack.cost_per_pack);
  return isNaN(n) ? null : n;
}

export default function QuickStockInPage() {
  const { user } = useAuth();
  const { day, workDate } = useOperatingDay();
  const outlet = resolveOutlet(user) ?? 1;
  const opDate = workDate || today();

  const [ingredients, setIngredients] = useState<Ingredient[]>([]);
  const [accounts, setAccounts] = useState<FinancialAccountName[]>([]);
  const [accountId, setAccountId] = useState("");
  const [rows, setRows] = useState<Record<number, RowState>>({});
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [submittedRecord, setSubmittedRecord] = useState<StockInRecord | null>(null);
  // Kept purely for the record — these beverage/no-slip deliveries aren't
  // standardized enough to auto-read, so photos attach here but are never
  // sent through extraction; uploaded in one call once the record exists
  // (right before submit), same upload-slip endpoint the main Stock In
  // page uses.
  const [photos, setPhotos] = useState<{ file: File; url: string }[]>([]);
  const photoRef = useRef<HTMLInputElement>(null);

  // useRef guard: prevents React StrictMode's simulated unmount+remount from
  // firing the effect twice, same convention as /staff/stock-in's own load.
  const prevOutlet = useRef<number | null>(null);
  useEffect(() => {
    if (prevOutlet.current === outlet) return;
    prevOutlet.current = outlet;
    Promise.all([
      api<Paginated<Ingredient>>("/ingredients/?active=true"),
      api<Paginated<FinancialAccountName>>("/financial-accounts/"),
    ]).then(([ing, acc]) => {
      setIngredients(ing.results);
      const active = acc.results.filter((a) => a.is_active && a.account_type !== "SALES_CHANNEL");
      setAccounts(active);
      const def = active.find((a) => a.is_primary_cash) ?? active[0];
      if (def) setAccountId(String(def.id));
    });
  }, [outlet]);

  const visible = useMemo(() => {
    const q = search.trim().toLowerCase();
    return ingredients
      .filter((ing) => (ing.group || "OTHER") === BEVERAGE_GROUP)
      .filter((ing) => !q || displayNameFor(ing).toLowerCase().includes(q) || ing.name.toLowerCase().includes(q))
      .sort((a, b) => displayNameFor(a).localeCompare(displayNameFor(b)));
  }, [ingredients, search]);

  function row(ingId: number): RowState {
    return rows[ingId] ?? { qty: 0, price: "", priceTouched: false };
  }

  function setQty(ing: Ingredient, qty: number) {
    setRows((prev) => {
      const cur = prev[ing.id] ?? { qty: 0, price: "", priceTouched: false };
      const unitCost = unitCostFor(ing);
      const price = cur.priceTouched
        ? cur.price
        : qty > 0 && unitCost != null
        ? (qty * unitCost).toFixed(2)
        : "";
      return { ...prev, [ing.id]: { qty, price, priceTouched: cur.priceTouched } };
    });
  }

  function setPrice(ingId: number, price: string) {
    setRows((prev) => {
      const cur = prev[ingId] ?? { qty: 0, price: "", priceTouched: false };
      return { ...prev, [ingId]: { ...cur, price, priceTouched: price.trim() !== "" } };
    });
  }

  const activeRows = useMemo(
    () => ingredients.filter((ing) => row(ing.id).qty > 0),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [ingredients, rows]
  );
  const grandTotal = activeRows.reduce((s, ing) => {
    const v = parseFloat(row(ing.id).price);
    return s + (isNaN(v) ? 0 : v);
  }, 0);

  function onPhotosChosen(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    if (files.length > 0) {
      setPhotos((prev) => [...prev, ...files.map((file) => ({ file, url: URL.createObjectURL(file) }))]);
    }
    e.target.value = "";
  }

  function removePhoto(i: number) {
    setPhotos((prev) => {
      const copy = [...prev];
      const [removed] = copy.splice(i, 1);
      if (removed) URL.revokeObjectURL(removed.url);
      return copy;
    });
  }

  async function submit() {
    if (activeRows.length === 0) {
      setMsg("Bump at least one item's quantity first.");
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      const items = activeRows.map((ing) => {
        const r = row(ing.id);
        return {
          ingredient: ing.id,
          source: "MANUAL",
          unit_captured: "PACK",
          confirmed_quantity: String(r.qty),
          pack_definition: ing.active_pack!.id,
          total_price: r.price.trim() || null,
        };
      });
      const rec = await api<StockInRecord>("/stock-in/", {
        method: "POST",
        body: JSON.stringify({
          outlet,
          stock_in_date: opDate,
          paid_from_account: accountId ? Number(accountId) : null,
          items,
        }),
      });
      if (photos.length > 0) {
        const form = new FormData();
        photos.forEach((p) => form.append("slip_image", p.file));
        await api(`/stock-in/${rec.id}/upload-slip/`, { method: "POST", body: form });
      }
      await api(`/stock-in/${rec.id}/submit/`, { method: "POST" });
      setSubmittedRecord(rec);
      setRows({});
      photos.forEach((p) => URL.revokeObjectURL(p.url));
      setPhotos([]);
      setMsg(null);
    } catch {
      setMsg("Could not submit — check quantities/prices and try again. Nothing was lost; it's saved as a draft on the Stock In page.");
    } finally {
      setBusy(false);
    }
  }

  if (day?.status === "CLOSED") {
    return (
      <div className="flex flex-col gap-3 pt-4">
        <h1 className="font-display text-xl font-bold">Beverage stock-in</h1>
        <div className="rounded border border-[#d8cdb0] bg-[#fffdf7] px-4 py-3 font-mono text-xs text-ink-soft">
          🔒 Today&apos;s day is closed. Stock In is not available until the next day starts.
        </div>
      </div>
    );
  }

  if (submittedRecord) {
    return (
      <div className="flex flex-col gap-4 pt-4">
        <h1 className="font-display text-xl font-bold">Beverage stock-in</h1>
        <div className="ticket flex flex-col gap-2">
          <p className="font-mono text-sm text-leaf-deep">Submitted for approval ✓</p>
          <p className="font-mono text-[11px] text-ink-soft">
            #SI-{String(submittedRecord.id).padStart(4, "0")} is now pending the owner&apos;s approval.
          </p>
          <div className="mt-2 flex gap-2">
            <button className="btn btn-primary flex-1" onClick={() => setSubmittedRecord(null)}>
              Enter another delivery
            </button>
            <Link href="/staff/stock-in" className="btn btn-ghost flex-1 text-center">
              View Stock In →
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-xl font-bold">Beverage stock-in</h1>
          <p className="text-xs text-ink-soft">No usable slip? Bump pack quantities directly.</p>
        </div>
        <Link href="/staff/stock-in" className="font-mono text-[11px] text-ink-soft underline">
          ‹ back
        </Link>
      </div>

      <input
        className="field-input"
        placeholder="Search beverages…"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />

      <div className="flex flex-col gap-2">
        {visible.length === 0 && (
          <p className="py-6 text-center font-mono text-xs text-ink-soft">No ingredients match.</p>
        )}
        {visible.map((ing) => {
          const r = row(ing.id);
          const hasPack = !!ing.active_pack;
          return (
            <div
              key={ing.id}
              className={`flex flex-col gap-2 rounded-lg border-2 px-4 py-3 ${
                r.qty > 0 ? "border-leaf/40 bg-leaf/5" : "border-[#d8cdb0] bg-[#fffdf7]"
              }`}
            >
              <p className="truncate font-display text-[14px] font-bold text-ink">
                {displayNameFor(ing)}
              </p>
              {hasPack ? (
                <>
                  <Stepper label="Packs" value={r.qty} onChange={(v) => setQty(ing, v)} />
                  {r.qty > 0 && (
                    <label className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[10px] uppercase tracking-wide text-ink-soft">Total price (৳)</span>
                      <input
                        className="field-input h-9 w-28 text-right font-mono text-sm font-semibold"
                        inputMode="decimal"
                        value={r.price}
                        onChange={(e) => setPrice(ing.id, e.target.value)}
                      />
                    </label>
                  )}
                </>
              ) : (
                <p className="font-mono text-[10px] text-ink-soft">
                  No pack set up yet — add it from Stock In's &quot;+ Add line manually&quot; instead.
                </p>
              )}
            </div>
          );
        })}
      </div>

      {activeRows.length > 0 && (
        <div className="ticket flex flex-col gap-3">
          <div className="flex items-center justify-between font-mono text-[11px] uppercase tracking-wide text-ink-soft">
            <span>{activeRows.length} item{activeRows.length === 1 ? "" : "s"} selected</span>
            <span className="font-mono text-sm font-bold text-ink normal-case tracking-normal">
              ৳{grandTotal.toFixed(2)}
            </span>
          </div>
          <div className="flex flex-col gap-2">
            <span className="field-label">Delivery slip photo (optional)</span>
            <p className="font-mono text-[10px] text-ink-soft">
              Not read automatically — kept with the record for reference, since this kind
              of slip isn&apos;t standardized enough to auto-extract.
            </p>
            {photos.length > 0 && (
              <div className="flex gap-2 overflow-x-auto">
                {photos.map((p, i) => (
                  <div key={p.url} className="relative flex-shrink-0">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={p.url}
                      alt={`slip page ${i + 1}`}
                      className="h-24 w-20 rounded border border-[#d8cdb0] object-cover"
                    />
                    <button
                      type="button"
                      className="absolute right-1 top-1 flex h-5 w-5 items-center justify-center rounded-full bg-[#241512]/70 text-[11px] text-white"
                      onClick={() => removePhoto(i)}
                      aria-label={`Remove page ${i + 1}`}
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            )}
            <input
              ref={photoRef}
              type="file"
              accept="image/*"
              multiple
              className="hidden"
              onChange={onPhotosChosen}
            />
            <button type="button" className="btn btn-ghost" onClick={() => photoRef.current?.click()}>
              {photos.length > 0 ? "+ Add more photo(s)" : "+ Attach slip photo(s)"}
            </button>
          </div>

          <div className="flex flex-col gap-1">
            <span className="field-label">Paid from account</span>
            <AccountPicker
              accounts={accounts}
              value={accountId}
              onChange={setAccountId}
              placeholder="— not specified —"
            />
          </div>
          {msg && <p className="font-mono text-[11px] text-chili-deep">{msg}</p>}
          <button className="btn btn-primary" disabled={busy} onClick={submit}>
            {busy ? "Submitting…" : "Submit for approval"}
          </button>
        </div>
      )}
    </div>
  );
}
