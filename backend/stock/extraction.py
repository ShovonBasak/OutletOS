from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ExtractedLine:
    raw_text: str
    extracted_quantity: float | None
    ingredient_id: int | None = None
    pack_definition_id: int | None = None
    unit_captured: str = "PACK"
    # Final cost paid for this line (tax/discount already included) — see
    # StockInItem.total_price. Computed from whatever richer breakdown the
    # slip/Excel parsing found, but that breakdown itself is never stored.
    total_price: float | None = None
