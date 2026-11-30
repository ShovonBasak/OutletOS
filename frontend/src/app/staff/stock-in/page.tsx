"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { api, ApiError, resolveOutlet } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useOperatingDay } from "@/lib/staffDay";
import { shortDate, today } from "@/lib/format";
import { Stamp } from "@/components/Stamp";
import AccountPicker from "@/components/AccountPicker";
import IngredientPicker from "@/components/IngredientPicker";
import { StockInItemEditModal, type StockInItemEditValues } from "@/components/StockInItemEditModal";
import { StockInItemList } from "@/components/StockInItemList";
import type { FinancialAccountName, Ingredient, Paginated, StockInItem, StockInRecord } from "@/lib/types";

// Strip /api suffix to get the backend root (e.g. http://192.168.0.236:8000).
// Django builds slip_image URLs using its own request host, which may differ
// from NEXT_PUBLIC_API_BASE — this normalises them so the browser can load them.
const BACKEND_ORIGIN = (process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000/api")
  .replace(/\/api\/?$/, "");

function mediaUrl(url: string | null | undefined): string | undefined {
  if (!url) return undefined;
  try {
    return BACKEND_ORIGIN + new URL(url).pathname;
  } catch {
    return BACKEND_ORIGIN + url;
  }
}

interface EditLine {
  ingredient: number | null;
  ingredient_name?: string;
  /** Supplier-facing name (active alias, else ingredient_name) — shown instead
   * of ingredient_name wherever staff see this line. */
  ingredient_display_name?: string | null;
  raw_extracted_text: string;
  source: "SLIP_EXTRACTED" | "MANUAL";
  unit_captured: "PACK" | "PIECE";
  extracted_quantity: string | null;
  confirmed_quantity: string;
  pack_definition: number | null;
  wasUnrecognized: boolean;
  yieldPieces?: string;
  yieldCost?: string;
  // Total paid for this line (tax/discount already included) — preserved
  // from Excel/OCR import, blank for a pure manual line until entered.
  total_price: string | null;
}

function StockInCard({
  record,
  onResume,
  onDelete,
}: {
  record: StockInRecord;
  onResume: (detail: StockInRecord) => void;
  onDelete: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<StockInRecord | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const label = record.invoice_number
    ? record.invoice_number
    : `#SI-${String(record.id).padStart(4, "0")}`;
  const itemCount = record.item_count ?? record.items?.length ?? 0;

  async function handleOpen() {
    const next = !open;
    setOpen(next);
    if (next && !detail) {
      setLoadingDetail(true);
      try {
        const full = await api<StockInRecord>(`/stock-in/${record.id}/`);
        setDetail(full);
      } finally {
        setLoadingDetail(false);
      }
    }
  }

  const items = detail?.items ?? [];

  return (
    <div className="rounded border border-[#d8cdb0] bg-paper">
      <button
        className="w-full px-3 pt-3 pb-2.5 text-left"
        onClick={handleOpen}
      >
        {/* Row 1: invoice label + status */}
        <div className="flex items-start justify-between gap-2 mb-2">
          <div className="min-w-0">
            <p className="font-mono text-[9px] uppercase tracking-widest text-ink-soft mb-0.5">Invoice</p>
            <p className="font-display text-sm font-bold text-ink truncate">{label}</p>
          </div>
          <Stamp status={record.status} flat />
        </div>
        {/* Row 2: meta fields + chevron */}
        <div className="flex items-end gap-5">
          <div>
            <p className="font-mono text-[9px] uppercase tracking-widest text-ink-soft">Date</p>
            <p className="font-mono text-[11px] text-ink">{shortDate(record.stock_in_date)}</p>
          </div>
          <div>
            <p className="font-mono text-[9px] uppercase tracking-widest text-ink-soft">Items</p>
            <p className="font-mono text-[11px] text-ink">
              {itemCount} {itemCount === 1 ? "ingredient" : "ingredients"}
            </p>
          </div>
          <span className="ml-auto font-mono text-[10px] text-ink-soft">
            {open ? "▴ less" : "▾ details"}
          </span>
        </div>
      </button>

      {open && (
        <div className="border-t border-[#d8cdb0] px-3 pb-3 pt-2">
          {loadingDetail ? (
            <p className="font-mono text-[11px] text-ink-soft">Loading…</p>
          ) : items.length === 0 ? (
            <p className="font-mono text-[11px] text-ink-soft">No lines.</p>
          ) : (
            <StockInItemList items={items} />
          )}
          {record.status === "DRAFT" && (
            <div className="mt-2 flex items-center gap-4">
              <button
                className="font-mono text-[11px] text-leaf-deep underline"
                onClick={() => {
                  if (detail) {
                    onResume(detail);
                  } else {
                    api<StockInRecord>(`/stock-in/${record.id}/`).then(onResume);
                  }
                }}
              >
                Resume editing →
              </button>
              <button
                className="font-mono text-[10px] text-chili underline"
                onClick={(e) => { e.stopPropagation(); onDelete(); }}
              >
                Delete draft
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function StockInPage() {
  const { user } = useAuth();
  const { day, workDate } = useOperatingDay();
  const outlet = resolveOutlet(user) ?? 1;
  const opDate = workDate || today();
  const fileRef    = useRef<HTMLInputElement>(null);
  const aliasedRef = useRef<Set<string>>(new Set());

  const PAGE_SIZE = 20;

  const [ingredients, setIngredients] = useState<Ingredient[]>([]);
  const [accounts, setAccounts] = useState<FinancialAccountName[]>([]);
  const [records, setRecords] = useState<StockInRecord[]>([]);
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [draft, setDraft] = useState<StockInRecord | null>(null);
  const [lines, setLines] = useState<EditLine[]>([]);
  const [accountId, setAccountId] = useState("");
  const [invoiceNo, setInvoiceNo] = useState("");
  const [busy, setBusy] = useState<string>("");
  const [msg, setMsg] = useState("");
  const [editingLineIndex, setEditingLineIndex] = useState<number | null>(null);

  const ingById = useMemo(() => {
    const m = new Map<number, Ingredient>();
    ingredients.forEach((i) => m.set(i.id, i));
    return m;
  }, [ingredients]);

  function toEditLines(items: StockInItem[]): EditLine[] {
    return items.map((it) => ({
      ingredient: it.ingredient,
      ingredient_name: it.ingredient_name,
      ingredient_display_name: it.ingredient_display_name ?? null,
      raw_extracted_text: it.raw_extracted_text ?? "",
      source: it.source,
      unit_captured: it.unit_captured,
      extracted_quantity: it.extracted_quantity ?? null,
      confirmed_quantity: String(it.confirmed_quantity),
      pack_definition: it.pack_definition,
      wasUnrecognized: it.ingredient == null,
      total_price: it.total_price ?? null,
    }));
  }

  async function loadStaticData() {
    const [ing, acc] = await Promise.all([
      api<Paginated<Ingredient>>("/ingredients/?active=true"),
      api<Paginated<FinancialAccountName>>("/financial-accounts/"),
    ]);
    setIngredients(ing.results);
    const activeAccounts = acc.results.filter((a) => a.is_active && a.account_type !== "SALES_CHANNEL");
    setAccounts(activeAccounts);
    const defAcc = activeAccounts.find((a) => a.is_primary_cash) ?? activeAccounts[0];
    if (defAcc) setAccountId(String(defAcc.id));
  }

  async function loadRecords(p = 1, append = false) {
    // sort=created: newest-uploaded first, regardless of stock_in_date — that
    // field can be a slip OCR misread and owner may later correct it, which
    // shouldn't reshuffle where staff finds the record they just submitted.
    const r = await api<Paginated<StockInRecord>>(
      `/stock-in/?outlet=${outlet}&page=${p}&page_size=${PAGE_SIZE}&sort=created`
    );
    setRecords((prev) => (append ? [...prev, ...r.results] : r.results));
    setPage(p);
    setHasMore(!!r.next);
    return r.results;
  }

  async function loadMore() {
    setLoadingMore(true);
    try {
      await loadRecords(page + 1, true);
    } finally {
      setLoadingMore(false);
    }
  }

  // useRef guard: prevents React StrictMode's simulated unmount+remount from
  // firing the effect twice, and also skips re-fetching when auth loads but
  // the computed outlet value doesn't actually change.
  const prevOutlet = useRef<number | null>(null);

  useEffect(() => {
    if (prevOutlet.current === outlet) return;
    prevOutlet.current = outlet;
    Promise.all([loadStaticData(), loadRecords()]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [outlet]);

  // The account picker and invoice number are their own local state (so
  // staff can freely edit them before saving) — sync from the server record
  // whenever one loads (resuming a draft, or after "Auto-read from slip"
  // fills them in), so a later save doesn't silently overwrite the
  // auto-populated value with whatever the fields still held from before.
  function syncAccountFromRecord(record: StockInRecord) {
    if (record.paid_from_account) setAccountId(String(record.paid_from_account));
    setInvoiceNo(record.invoice_number ?? "");
  }

  async function startOrResume() {
    setMsg("");
    const existing = records.find((r) => r.status === "DRAFT");
    if (existing) {
      setBusy("new");
      try {
        const full = await api<StockInRecord>(`/stock-in/${existing.id}/`);
        setDraft(full);
        setLines(toEditLines(full.items ?? []));
        syncAccountFromRecord(full);
      } finally {
        setBusy("");
      }
      return;
    }
    setBusy("new");
    try {
      const rec = await api<StockInRecord>("/stock-in/", {
        method: "POST",
        body: JSON.stringify({ outlet, stock_in_date: opDate, items: [] }),
      });
      setDraft(rec);
      setLines([]);
      setInvoiceNo("");
      // Give it a slot in the list immediately (sort=created already puts
      // the newest first, so the top is where it belongs) — the editor
      // below renders in place of this record's own card, never as a
      // second, separate "new stock-in" section floating above the list.
      setRecords((prev) => [rec, ...prev]);
    } finally {
      setBusy("");
    }
  }

  async function onSlipChosen(e: React.ChangeEvent<HTMLInputElement>) {
    const files = e.target.files;
    if (!files || files.length === 0 || !draft) return;
    setBusy("upload");
    setMsg("");
    try {
      const form = new FormData();
      for (const file of Array.from(files)) form.append("slip_image", file);
      const rec = await api<StockInRecord>(`/stock-in/${draft.id}/upload-slip/`, {
        method: "POST",
        body: form,
      });
      setDraft(rec);
      setMsg(
        files.length > 1
          ? `${files.length} slip pages attached. Tap "Auto-read from slip".`
          : 'Slip attached. Tap "Auto-read from slip". If the invoice continues onto another photo, attach that page too before reading.'
      );
    } finally {
      setBusy("");
      e.target.value = "";
    }
  }

  async function removeSlipImage(imageId: number) {
    if (!draft) return;
    setBusy("upload");
    setMsg("");
    try {
      const rec = await api<StockInRecord>(`/stock-in/${draft.id}/remove-slip-image/`, {
        method: "POST",
        body: JSON.stringify({ image: imageId }),
      });
      setDraft(rec);
    } finally {
      setBusy("");
    }
  }

  async function extract() {
    if (!draft) return;
    setBusy("extract");
    setMsg("");
    try {
      const rec = await api<StockInRecord & { extracted_count: number }>(
        `/stock-in/${draft.id}/extract/`,
        { method: "POST" }
      );
      setDraft(rec);
      setLines(toEditLines(rec.items ?? []));
      syncAccountFromRecord(rec);
      const unresolved = (rec.items ?? []).filter((i) => i.ingredient == null).length;
      setMsg(
        rec.extracted_count > 0
          ? `Read ${rec.extracted_count} line(s)${unresolved ? ` · ${unresolved} unrecognized — match them below` : ""}.`
          : "Couldn’t read any lines. Add them manually below."
      );
    } catch (err) {
      setMsg(
        err instanceof ApiError && err.status === 503
          ? "Auto-read is unavailable — enter lines manually."
          : "Extraction failed. Enter lines manually."
      );
    } finally {
      setBusy("");
    }
  }

  function addManualLine() {
    const ing = ingredients[0];
    setLines((ls) => [
      ...ls,
      {
        ingredient: ing?.id ?? null,
        ingredient_name: ing?.name,
        ingredient_display_name: displayNameFor(ing) ?? null,
        raw_extracted_text: "",
        source: "MANUAL",
        unit_captured: ing?.active_pack ? "PACK" : "PIECE",
        extracted_quantity: null,
        confirmed_quantity: "1",
        pack_definition: ing?.active_pack?.id ?? null,
        wasUnrecognized: false,
        total_price: null,
      },
    ]);
  }

  function updateLine(i: number, patch: Partial<EditLine>) {
    setLines((ls) => ls.map((l, idx) => (idx === i ? { ...l, ...patch } : l)));
  }

  // Same preference as IngredientPicker's own trigger label: active alias
  // (what the supplier/staff actually call it) over the canonical name.
  function displayNameFor(ing: Ingredient | undefined): string | undefined {
    return ing && (ing.aliases?.find((a) => a.is_active)?.alias_text ?? ing.name);
  }

  function setLineIngredient(i: number, ingredientId: number) {
    const ing = ingById.get(ingredientId);
    updateLine(i, {
      ingredient: ingredientId,
      ingredient_name: ing?.name,
      ingredient_display_name: displayNameFor(ing) ?? null,
      pack_definition: ing?.active_pack?.id ?? null,
    });
  }

  function removeLine(i: number) {
    setLines((ls) => ls.filter((_, idx) => idx !== i));
  }

  function lineNeedsYield(l: EditLine) {
    return l.ingredient != null && l.unit_captured === "PACK" && l.pack_definition == null;
  }

  const draftTotal = useMemo(
    () =>
      lines.reduce((s, l) => {
        const v = parseFloat(l.total_price ?? "");
        return s + (isNaN(v) ? 0 : v);
      }, 0),
    [lines]
  );
  // Compared against the slip's own printed total (when extracted) so a
  // missing/duplicated/misread line surfaces before submission.
  const slipTotal = draft?.slip_grand_total ? parseFloat(draft.slip_grand_total) : null;
  const draftTotalDiff = slipTotal != null && !isNaN(slipTotal) ? draftTotal - slipTotal : null;
  const draftTotalMismatch = draftTotalDiff != null && Math.abs(draftTotalDiff) >= 1;

  async function persist(): Promise<StockInRecord | null> {
    if (!draft) return null;
    const prepared: EditLine[] = [];
    for (const l of lines) {
      const line = { ...l };
      // Create the pack yield on the spot if a PACK line has no pack yet.
      if (lineNeedsYield(line) && line.yieldPieces) {
        const pack = await api<{ id: number }>("/pack-definitions/", {
          method: "POST",
          body: JSON.stringify({
            ingredient: line.ingredient,
            pieces_per_pack: line.yieldPieces,
            cost_per_pack: line.yieldCost || "0",
            effective_from: today(),
          }),
        });
        line.pack_definition = pack.id;
      }
      // Remember supplier wording so it auto-resolves next time.
      if (line.wasUnrecognized && line.ingredient && line.raw_extracted_text) {
        const key = `${line.ingredient}:${line.raw_extracted_text}`;
        if (!aliasedRef.current.has(key)) {
          await api("/supplier-aliases/", {
            method: "POST",
            body: JSON.stringify({
              ingredient: line.ingredient,
              alias_text: line.raw_extracted_text,
            }),
          }).catch(() => {});
          aliasedRef.current.add(key);
        }
      }
      prepared.push(line);
    }
    const items = prepared
      .filter((l) => Number(l.confirmed_quantity) > 0)
      .map((l) => ({
        ingredient: l.ingredient,
        raw_extracted_text: l.raw_extracted_text,
        source: l.source,
        unit_captured: l.unit_captured,
        extracted_quantity: l.extracted_quantity,
        confirmed_quantity: l.confirmed_quantity,
        pack_definition: l.pack_definition,
        total_price: l.total_price ?? null,
      }));
    const rec = await api<StockInRecord>(`/stock-in/${draft.id}/`, {
      method: "PUT",
      body: JSON.stringify({
        outlet,
        stock_in_date: draft.stock_in_date,
        paid_from_account: accountId ? Number(accountId) : null,
        invoice_number: invoiceNo.trim(),
        items,
      }),
    });
    setDraft(rec);
    setLines(toEditLines(rec.items ?? []));
    return rec;
  }

  async function save() {
    setBusy("save");
    setMsg("");
    try {
      await persist();
      setMsg("Saved ✓");
    } finally {
      setBusy("");
    }
  }

  async function submit() {
    if (!draft) return;
    setBusy("submit");
    setMsg("");
    try {
      const rec = await persist();
      if (rec && (rec.unresolved_count ?? 0) > 0) {
        setMsg(`Resolve ${rec.unresolved_count ?? 0} line(s) first (unknown ingredient or missing pack yield).`);
        return;
      }
      await api(`/stock-in/${draft.id}/submit/`, { method: "POST" });
      setDraft(null);
      setLines([]);
      setMsg("Submitted for approval ✓");
      loadRecords();
    } catch {
      setMsg("Submit failed — resolve all lines and add at least one.");
    } finally {
      setBusy("");
    }
  }

  if (day?.status === "CLOSED") {
    return (
      <div className="flex flex-col gap-3 pt-4">
        <h1 className="font-display text-xl font-bold">Stock In</h1>
        <div className="rounded border border-[#d8cdb0] bg-[#fffdf7] px-4 py-3 font-mono text-xs text-ink-soft">
          🔒 Today&apos;s day is closed. Stock In is not available until the next day starts.
        </div>
      </div>
    );
  }

  // Rendered in place of this record's own card within the list below (see
  // `records.map`) — never as a second, separate "new stock-in" section
  // floating above the list. A brand-new draft gets a slot in `records`
  // immediately (see startOrResume) so this always has somewhere to sit.
  const draftEditor = draft && (
    <div className="ticket flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <p className="font-mono text-[11px] uppercase tracking-wide text-ink-soft">
          Editing draft #{draft.id}
        </p>
        <button className="font-mono text-[10px] text-ink-soft underline" onClick={() => setDraft(null)}>
          close
        </button>
      </div>

          <div className="flex flex-col gap-2">
            <span className="field-label">Delivery slip</span>
            {draft.slip_images.length > 0 ? (
              <div className="flex gap-2 overflow-x-auto">
                {draft.slip_images.map((img, idx) => (
                  <div key={img.id} className="relative flex-shrink-0">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={mediaUrl(img.image)}
                      alt={`delivery slip page ${idx + 1}`}
                      className="h-32 w-24 rounded border border-[#d8cdb0] object-cover"
                    />
                    <span className="absolute left-1 top-1 rounded bg-[#241512]/70 px-1 font-mono text-[9px] text-white">
                      {idx + 1}
                    </span>
                    <button
                      type="button"
                      className="absolute right-1 top-1 flex h-5 w-5 items-center justify-center rounded-full bg-[#241512]/70 text-[11px] text-white"
                      disabled={busy === "upload"}
                      onClick={() => removeSlipImage(img.id)}
                      aria-label={`Remove page ${idx + 1}`}
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            ) : null}
            <input
              ref={fileRef}
              type="file"
              accept="image/*"
              multiple
              className="hidden"
              onChange={onSlipChosen}
            />
            <p className="text-[10px] text-ink-soft">
              Invoice spans more than one photo? Attach every page — they&apos;re read together as one slip.
            </p>
            <div className="flex gap-2">
              <button className="btn btn-ghost flex-1" disabled={busy === "upload"} onClick={() => fileRef.current?.click()}>
                {busy === "upload" ? "Uploading…" : draft.slip_images.length > 0 ? "+ Add page(s)" : "+ Attach slip"}
              </button>
              <button className="btn btn-primary flex-1" disabled={draft.slip_images.length === 0 || busy === "extract"} onClick={extract}>
                {busy === "extract" ? "Reading…" : "Auto-read from slip"}
              </button>
            </div>
          </div>

          {/* Invoice number — auto-filled by "Auto-read from slip", editable to correct */}
          <div className="flex flex-col gap-1">
            <span className="field-label">Invoice no.</span>
            <input
              type="text"
              className="field-input"
              placeholder="e.g. INV-2024-001"
              value={invoiceNo}
              onChange={(e) => setInvoiceNo(e.target.value)}
            />
          </div>

          {/* Payment account */}
          <div className="flex flex-col gap-1">
            <span className="field-label">Paid from account</span>
            <AccountPicker
              accounts={accounts}
              value={accountId}
              onChange={setAccountId}
              placeholder="— not specified —"
            />
          </div>

          {/* Editable ingredient lines — a clean summary row + "Edit" popup
              once resolved; the "unrecognized"/"needs pack yield" prompts
              stay inline since they block submission, not optional corrections. */}
          <div className="flex flex-col gap-3">
            {lines.map((l, i) => {
              const unrecognized = l.ingredient == null;
              const needYield = lineNeedsYield(l);
              return (
                <div
                  key={i}
                  className={`flex flex-col gap-2 rounded-lg border-2 px-4 py-3 ${
                    unrecognized || needYield ? "border-chili/50 bg-chili/10" : "border-[#d8cdb0] bg-[#fffdf7]"
                  }`}
                >
                  {unrecognized ? (
                    <div>
                      {l.raw_extracted_text && (
                        <p className="font-display text-[14px] font-bold text-chili-deep">
                          {l.raw_extracted_text}
                          <span className="ml-1.5 font-mono text-[12px] font-semibold text-chili-deep/70">
                            × {l.confirmed_quantity} {l.unit_captured === "PACK" ? "pack(s)" : "pcs"}
                          </span>
                        </p>
                      )}
                      <span className="mt-1 inline-block font-mono text-[10px] uppercase tracking-wide text-chili">
                        Unrecognized — match it
                      </span>
                      <IngredientPicker
                        ingredients={ingredients}
                        value={null}
                        onChange={(id) => setLineIngredient(i, id)}
                        placeholder="Choose ingredient…"
                        className="mt-1"
                      />
                    </div>
                  ) : (
                    <>
                      {/* Headline + hero price on top — same pattern as
                          TransactionCard/StockInItemList. Quantity rides as
                          trailing text on the headline ("Name × 5 pack(s)")
                          instead of a separate chip. */}
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-display text-[14px] font-bold text-ink">
                            {l.ingredient_display_name ?? l.ingredient_name}
                            <span className="ml-1.5 font-mono text-[12px] font-semibold text-ink-soft">
                              × {l.confirmed_quantity} {l.unit_captured === "PACK" ? "pack(s)" : (ingById.get(l.ingredient!)?.base_unit ?? "pcs")}
                            </span>
                          </p>
                          {l.raw_extracted_text && (
                            <p className="mt-0.5 truncate font-mono text-[11px] text-ink-soft">
                              {l.raw_extracted_text}
                            </p>
                          )}
                        </div>
                        <p className="shrink-0 font-mono text-[16px] font-bold text-ink">
                          {l.total_price ? `৳${Number(l.total_price).toFixed(2)}` : "—"}
                        </p>
                      </div>
                      <div className="flex items-center justify-end gap-4 border-t border-dotted border-[#d8cdb0] pt-2 font-mono text-[11px]">
                        <button className="text-gold-deep underline" onClick={() => setEditingLineIndex(i)}>
                          Edit
                        </button>
                        <button className="text-chili underline" onClick={() => removeLine(i)}>
                          Remove
                        </button>
                      </div>
                    </>
                  )}

                  {needYield && (
                    <div className="mt-1.5 rounded bg-chili/10 px-2 py-1.5">
                      <p className="font-mono text-[10px] text-chili-deep">
                        How many pieces does 1 pack make?
                      </p>
                      <div className="mt-1 flex gap-1.5">
                        <input
                          className="field-input !px-1.5 !py-1 flex-1"
                          placeholder="pcs/pack"
                          inputMode="decimal"
                          value={l.yieldPieces ?? ""}
                          onChange={(e) => updateLine(i, { yieldPieces: e.target.value })}
                        />
                        <input
                          className="field-input !px-1.5 !py-1 flex-1"
                          placeholder="cost/pack ৳"
                          inputMode="decimal"
                          value={l.yieldCost ?? ""}
                          onChange={(e) => updateLine(i, { yieldCost: e.target.value })}
                        />
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
            <button className="btn btn-ghost" onClick={addManualLine}>
              + Add line manually
            </button>
            <p className="font-mono text-[10px] text-ink-soft/70">
              No invoice for this delivery (e.g. beverages)? Add each item manually above with its price — a slip isn&apos;t required.
            </p>
          </div>

          {editingLineIndex !== null && lines[editingLineIndex] && (
            <StockInItemEditModal
              open
              onClose={() => setEditingLineIndex(null)}
              title={`Editing: ${lines[editingLineIndex].ingredient_display_name ?? lines[editingLineIndex].ingredient_name ?? "item"}`}
              ingredients={ingredients}
              basePackUnitLabel={
                lines[editingLineIndex].ingredient
                  ? ingById.get(lines[editingLineIndex].ingredient!)?.base_unit
                  : undefined
              }
              initial={{
                ingredient: lines[editingLineIndex].ingredient,
                unit_captured: lines[editingLineIndex].unit_captured,
                confirmed_quantity: lines[editingLineIndex].confirmed_quantity,
                total_price: lines[editingLineIndex].total_price ?? "",
              }}
              onSave={(values) => {
                const ing = values.ingredient != null ? ingById.get(values.ingredient) : undefined;
                updateLine(editingLineIndex, {
                  ingredient: values.ingredient,
                  ingredient_name: ing?.name ?? lines[editingLineIndex].ingredient_name,
                  ingredient_display_name: ing
                    ? displayNameFor(ing) ?? null
                    : lines[editingLineIndex].ingredient_display_name,
                  pack_definition: ing?.active_pack?.id ?? lines[editingLineIndex].pack_definition,
                  unit_captured: values.unit_captured,
                  confirmed_quantity: values.confirmed_quantity,
                  total_price: values.total_price || null,
                });
              }}
            />
          )}

          {draftTotal > 0 && (
            <div className="flex items-center justify-between border-t border-dashed border-[#d8cdb0] pt-2">
              <span className="font-mono text-[10px] uppercase tracking-wide text-ink-soft">Total (this stock-in)</span>
              <span className="font-mono text-sm font-bold text-ink">৳{draftTotal.toFixed(2)}</span>
            </div>
          )}

          {draftTotalMismatch && (
            <p className="rounded border border-chili bg-[#fdece1] px-2 py-1.5 font-mono text-[11px] font-semibold text-chili-deep">
              ⚠ Line totals add up to ৳{draftTotal.toFixed(2)}, but the slip total is ৳{slipTotal!.toFixed(2)}
              {" "}(off by ৳{Math.abs(draftTotalDiff!).toFixed(2)}) — check for a missing, duplicated, or misread line.
            </p>
          )}

          <div className="flex gap-2">
            <button className="btn btn-ghost flex-1" disabled={busy === "save"} onClick={save}>
              {busy === "save" ? "Saving…" : "Save draft"}
            </button>
            <button className="btn btn-primary flex-1" disabled={busy === "submit" || lines.length === 0} onClick={submit}>
              {busy === "submit" ? "…" : "Submit for approval"}
            </button>
          </div>
        </div>
      );

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="font-display text-xl font-bold">Stock In</h1>
        <p className="text-xs text-ink-soft">Receive ingredients · slip optional</p>
      </div>

      {/* Two clearly-named entry points instead of one generic "+ New" —
          Beverage deliveries rarely come with a usable slip (see
          /staff/stock-in/quick, locked to the Beverage group only);
          everything else — CP Bangladesh's own products and any other
          supplier's supplies — keeps the full slip/Excel/manual flow below. */}
      {!draft && (
        <div className="grid grid-cols-2 gap-3">
          <Link href="/staff/stock-in/quick" className="tile text-left">
            <span className="n">🥤</span>
            <span className="l">Beverage</span>
          </Link>
          <button className="tile text-left" disabled={busy === "new"} onClick={startOrResume}>
            <span className="n">📦</span>
            <span className="l">{busy === "new" ? "…" : "Ingredients & Supplies"}</span>
          </button>
        </div>
      )}

      {msg && <p className="font-mono text-xs text-ink-soft">{msg}</p>}

      <div className="flex flex-col gap-2">
        {records.map((r) =>
          r.id === draft?.id ? (
            <div key={r.id}>{draftEditor}</div>
          ) : (
            <StockInCard
              key={r.id}
              record={r}
              onResume={(detail) => { setDraft(detail); setLines(toEditLines(detail.items ?? [])); }}
              onDelete={async () => {
                await api(`/stock-in/${r.id}/`, { method: "DELETE" });
                loadRecords();
              }}
            />
          )
        )}
        {records.length === 0 && <p className="font-mono text-xs text-ink-soft">No stock-ins yet.</p>}
        {hasMore && (
          <button
            className="btn btn-ghost w-full font-mono text-[11px]"
            disabled={loadingMore}
            onClick={loadMore}
          >
            {loadingMore ? "Loading…" : "Load more"}
          </button>
        )}
      </div>
    </div>
  );
}
