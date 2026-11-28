"use client";

import { useEffect, useRef, useState } from "react";
import { useOwnerOutlet } from "@/lib/ownerOutlet";

/** Desktop sidebar outlet switcher — sits where the plain outlet-name label
 * used to be. A single-outlet org (every real tenant today) sees that same
 * plain label, no dropdown affordance; it only becomes interactive once
 * there's more than one outlet to switch between. See lib/ownerOutlet.tsx
 * for where outlets/selectedOutlet come from. */
export function OutletSwitcher({ fallbackName }: { fallbackName: string }) {
  const { outlets, selectedOutlet, selectOutlet } = useOwnerOutlet();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onClickOutside(e: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, [open]);

  const label = selectedOutlet?.name ?? fallbackName;

  if (outlets.length <= 1) {
    return (
      <span className="truncate font-display text-[13px] font-bold text-gold">{label}</span>
    );
  }

  return (
    <div ref={rootRef} className="relative min-w-0 flex-1">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between gap-1.5 rounded-md px-1 py-0.5 text-left transition hover:bg-white/[0.08]"
        aria-label="Switch outlet"
        aria-expanded={open}
      >
        <span className="truncate font-display text-[13px] font-bold text-gold">{label}</span>
        <span className={`shrink-0 text-[8px] text-white/40 transition-transform ${open ? "rotate-180" : ""}`}>
          ▾
        </span>
      </button>

      {open && (
        <div className="absolute left-0 top-full z-20 mt-1 w-[220px] rounded-lg border border-white/10 bg-ink py-1 shadow-xl">
          <p className="px-3 pb-1 pt-1.5 font-mono text-[9px] uppercase tracking-widest text-white/35">
            Switch outlet
          </p>
          {outlets.map((o) => (
            <button
              key={o.id}
              onClick={() => { selectOutlet(o.id); setOpen(false); }}
              className={`flex w-full items-center justify-between gap-2 px-3 py-2 text-left font-mono text-[11px] transition hover:bg-white/[0.08] ${
                selectedOutlet?.id === o.id ? "text-gold" : "text-white/70"
              }`}
            >
              <span className="truncate">{o.name}</span>
              {selectedOutlet?.id === o.id && <span className="text-[10px]">✓</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
