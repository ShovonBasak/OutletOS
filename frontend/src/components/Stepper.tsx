"use client";

// Shared −/value/+ integer control — used anywhere staff bump a whole-number
// count (closing's Remains/Wastage, quick stock-in's pack quantities). The
// text input stays directly editable too, clamped to [0, max].
export function Stepper({
  label,
  value,
  onChange,
  max,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  max?: number;
}) {
  const atMax = max !== undefined && value >= max;
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="w-16 font-mono text-[11px] uppercase tracking-wide text-ink-soft">
        {label}
      </span>
      <div className="flex items-center gap-1">
        <button
          type="button"
          className="flex h-9 w-9 items-center justify-center rounded border border-[#d8cdb0] bg-paper font-mono text-base text-ink active:bg-paper-dim disabled:opacity-40"
          onClick={() => onChange(Math.max(0, value - 1))}
          disabled={value <= 0}
        >
          −
        </button>
        <input
          className={`field-input h-9 !w-16 !px-0 text-center font-mono text-sm font-semibold ${atMax ? "!border-chili/50 !bg-chili/5" : ""}`}
          inputMode="numeric"
          value={value}
          onChange={(e) => {
            const n = parseInt(e.target.value, 10);
            if (!isNaN(n) && n >= 0) onChange(max !== undefined ? Math.min(n, max) : n);
            else if (e.target.value === "") onChange(0);
          }}
        />
        <button
          type="button"
          className="flex h-9 w-9 items-center justify-center rounded border border-[#d8cdb0] bg-paper font-mono text-base text-ink active:bg-paper-dim disabled:opacity-40"
          onClick={() => onChange(value + 1)}
          disabled={atMax}
        >
          +
        </button>
      </div>
    </div>
  );
}
