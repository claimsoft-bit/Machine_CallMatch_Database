from __future__ import annotations

from dataclasses import dataclass, field


VALID_FITMENT_STATUSES = {
    "fits",
    "does_not_fit",
    "conditional",
    "unknown",
    "needs_more_info",
}


@dataclass(frozen=True)
class ExtractedFitmentCase:
    customer_question: str
    machine_make: str | None
    machine_model: str | None
    machine_year: int | None
    machine_type: str | None
    serial_number: str | None
    attachment_or_part: str | None
    product_sku: str | None
    fitment_status: str
    fitment_answer: str
    constraints: list[str] = field(default_factory=list)
    required_specs: dict[str, str | int | float | None] = field(default_factory=dict)
    confidence: float = 0.0
    evidence_quote: str | None = None
    needs_human_review: bool = True
    review_notes: str | None = None

    def __post_init__(self) -> None:
        if self.fitment_status not in VALID_FITMENT_STATUSES:
            raise ValueError(f"Invalid fitment status: {self.fitment_status}")
