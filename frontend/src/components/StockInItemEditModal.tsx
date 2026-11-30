"use client";

import { useEffect, useState } from "react";
import { BottomSheet } from "@/components/BottomSheet";
import IngredientPicker, { type PickerIngredient } from "@/components/IngredientPicker";

export interface StockInItemEditValues {
  ingredient: number | null;
  unit_captured: "PACK" | "PIECE";
  confirmed_quantity: string;
  total_price: string;
}

/** Popup for correcting one stock-in line — ingredient, quantity, total price.
 * Shared between the staff DRAFT editor (saves into local component state) and
 * the owner's PENDING review (saves immediately via POST .../edit-item/) —
 * only what `onSave` does differs between the two call sites. */
export function StockInItemEditModal({
  open,
  onClose,
  title,
  initial,
  basePackUnitLabel,
  ingredients,
  onSave,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  initial: StockInItemEditValues;
  /** The selected ingredient's own base unit label (e.g. "piece", "portion") —
   * used as the PIECE option's label, same convention as the rest of the app. */
  basePackUnitLabel?: string;
  ingredients: PickerIngredient[];
  onSave: (values: StockInItemEditValues) => Promise<void> | void;
}) {
  const [ingredient, setIngredient] = useState<number | null>(initial.ingredient);
  const [unit, setUnit] = useState<"PACK" | "PIECE">(initial.unit_captured);
  const [qty, setQty] = useState(initial.confirmed_quantity);
  const [price, setPrice] = useState(initial.total_price);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setIngredient(initial.ingredient);
    setUnit(initial.unit_captured);
    setQty(initial.confirmed_quantity);
    setPrice(initial.total_price);
    setError(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  async function save() {
    if (!ingredient) { setError("Choose an ingredient."); return; }
    if (!qty || Number(qty) <= 0) { setError("Enter a quantity greater than 0."); return; }
    setSaving(true);
    setError(null);
    try {
      await onSave({
        ingredient, unit_captured: unit, confirmed_quantity: qty, total_price: price,
      });
      onClose();
    } catch {
      setError("Could not save — try again.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <BottomSheet open={open} onClose={onClose}>
      <div className="flex flex-col gap-4 px-5 pb-6">
        <p className="font-display text-[16px] font-bold text-ink">{title}</p>

        <label className="flex flex-col gap-1.5">
          <span className="field-label">Ingredient</span>
          <IngredientPicker
            ingredients={ingredients}
            value={ingredient}
            onChange={setIngredient}
          />
        </label>

        <div className="flex items-end gap-2">
          <label className="flex flex-1 flex-col gap-1.5">
            <span className="field-label">Quantity</span>
            <input
              className="field-input"
              inputMode="decimal"
              value={qty}
              onChange={(e) => setQty(e.target.value)}
            />
          </label>
          <label className="flex flex-1 flex-col gap-1.5">
            <span className="field-label">Unit</span>
            <select
              className="field-input"
              value={unit}
              onChange={(e) => setUnit(e.target.value as "PACK" | "PIECE")}
            >
              <option value="PACK">pack(s)</option>
              <option value="PIECE">{basePackUnitLabel ?? "piece"}</option>
            </select>
          </label>
        </div>

        <label className="flex flex-col gap-1.5">
          <span className="field-label">Total price (৳)</span>
          <input
            className="field-input"
            inputMode="decimal"
            placeholder="Total paid for this line"
            value={price}
            onChange={(e) => setPrice(e.target.value)}
          />
        </label>

        {error && <p className="font-mono text-[11px] text-chili-deep">{error}</p>}

        <div className="flex gap-2">
          <button className="btn btn-primary flex-1" disabled={saving} onClick={save}>
            {saving ? "Saving…" : "Save"}
          </button>
          <button className="btn btn-ghost flex-1" disabled={saving} onClick={onClose}>Cancel</button>
        </div>
      </div>
    </BottomSheet>
  );
}
