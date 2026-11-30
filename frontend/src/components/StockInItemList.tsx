"use client";

import type { StockInItem } from "@/lib/types";

function fmt(val: string | null | undefined, decimals = 2): string {
  if (val == null || val === "") return "—";
  const n = parseFloat(val);
  return isNaN(n) ? "—" : n.toFixed(decimals);
}

function fmtQty(val: string | null | undefined): string {
  if (val == null || val === "") return "—";
  const n = parseFloat(val);
  return isNaN(n) ? "—" : String(Number(n));
}

function qtyLabel(item: StockInItem): string {
  const unit = item.unit_captured === "PACK" ? "pack" : (item.base_unit ?? "unit");
  const n = parseFloat(item.confirmed_quantity ?? "");
  const plural = !isNaN(n) && n !== 1 ? "s" : "";
  return `${fmtQty(item.confirmed_quantity)} ${unit}${plural}`;
}

// One line item, as its own small receipt card — same pattern as
// TransactionCard (headline + hero figure top row), so a line with a long
// slip name and an alias name has somewhere to breathe and the price reads
// as the one clear "headline number". Quantity rides as trailing text on
// the headline itself ("Alias name × 5 packs") rather than as a separate
// chip competing for attention.
function StockInItemCard({
  item,
  editable,
  onEditItem,
}: {
  item: StockInItem;
  editable: boolean;
  onEditItem?: (item: StockInItem) => void;
}) {
  return (
    <div className="flex flex-col gap-2 rounded-lg border-2 border-[#d8cdb0] bg-[#fffdf7] px-4 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          {item.is_unrecognized ? (
            <>
              <p className="truncate font-display text-[14px] font-bold text-chili-deep">
                {item.raw_extracted_text || "Unrecognized item"}
                <span className="ml-1.5 font-mono text-[12px] font-semibold text-chili-deep/70">
                  × {qtyLabel(item)}
                </span>
              </p>
              <span className="mt-1 inline-block rounded bg-chili/10 px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wide text-chili-deep">
                unrecognized
              </span>
            </>
          ) : (
            <>
              {/* The alias/resolved name is the headline, with quantity
                  riding along as trailing text — the slip's own wording
                  (when this line came from a slip/Excel import) sits
                  underneath as context, not competing for attention. */}
              <p className="truncate font-display text-[14px] font-bold text-ink">
                {item.ingredient_display_name ?? item.ingredient_name ?? "—"}
                <span className="ml-1.5 font-mono text-[12px] font-semibold text-ink-soft">
                  × {qtyLabel(item)}
                </span>
              </p>
              {item.raw_extracted_text && (
                <p className="mt-0.5 truncate font-mono text-[11px] text-ink-soft">
                  {item.raw_extracted_text}
                </p>
              )}
            </>
          )}
        </div>
        <p className="shrink-0 font-mono text-[16px] font-bold text-ink">
          {item.total_price ? `৳${fmt(item.total_price)}` : "—"}
        </p>
      </div>

      {editable && (
        <div className="flex justify-end border-t border-dotted border-[#d8cdb0] pt-2">
          <button
            className="font-mono text-[11px] text-gold-deep underline"
            onClick={() => onEditItem?.(item)}
          >
            Edit
          </button>
        </div>
      )}
    </div>
  );
}

export function StockInItemList({
  items,
  expectedTotal,
  editable = false,
  onEditItem,
}: {
  items: StockInItem[];
  /** Slip's own printed grand total (after tax), if known — compared against the
   * summed line totals below so a mismatch (e.g. a missed/misread line) surfaces
   * before approval instead of only being caught by manually re-adding the slip. */
  expectedTotal?: string | number | null;
  /** Only true for a PENDING record — items are editable before approval only. */
  editable?: boolean;
  onEditItem?: (item: StockInItem) => void;
}) {
  const itemsTotal = items.reduce((s, i) => {
    const v = parseFloat(i.total_price ?? "");
    return s + (isNaN(v) ? 0 : v);
  }, 0);
  const expected = expectedTotal != null && expectedTotal !== "" ? parseFloat(String(expectedTotal)) : null;
  const diff = expected != null && !isNaN(expected) ? itemsTotal - expected : null;
  const mismatched = diff != null && Math.abs(diff) >= 1;

  return (
    <div className="mt-2 flex flex-col gap-2">
      {items.map((item, i) => (
        <StockInItemCard key={item.id ?? i} item={item} editable={editable} onEditItem={onEditItem} />
      ))}

      <div className="flex items-center justify-between px-1 pt-1 font-mono text-[11px] uppercase tracking-wide text-ink-soft">
        <span>Total</span>
        <span className="font-mono text-[13px] font-bold text-ink normal-case tracking-normal">
          ৳{itemsTotal.toFixed(2)}
        </span>
      </div>

      {mismatched && (
        <p className="mt-1 rounded border border-chili bg-[#fdece1] px-2 py-1.5 font-mono text-[11px] font-semibold text-chili-deep">
          ⚠ Line totals add up to ৳{itemsTotal.toFixed(2)}, but the slip total is ৳{expected!.toFixed(2)}
          {" "}(off by ৳{Math.abs(diff!).toFixed(2)}) — check for a missing, duplicated, or misread line.
        </p>
      )}
    </div>
  );
}
