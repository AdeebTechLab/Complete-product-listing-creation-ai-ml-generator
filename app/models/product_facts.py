"""Structured facts produced by the local product analyzer.

Only observed/supported facts belong here. Brand, material, size, condition
and specifications are deliberately absent unless a future verified source
supplies them.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class ProductFacts:
    product_type: str  # classifier class, e.g. "Footwear"
    display_name: str  # e.g. "black footwear"
    confidence: float
    margin: float
    needs_review: bool
    dominant_colour: str | None = None
    secondary_colour: str | None = None
    features: list[str] = field(default_factory=list)
    probabilities: dict[str, float] = field(default_factory=dict)
    per_image_labels: list[str] = field(default_factory=list)
    quality_warnings: list[str] = field(default_factory=list)

    @property
    def wearable(self) -> bool:
        return self.product_type in {
            "Bags",
            "Clothing",
            "Eyewear",
            "Footwear",
            "Jewellery",
            "Watches",
        }

    @property
    def route(self) -> str:
        """Category route used to prevent unsafe try-on placement."""
        return {
            "Clothing": "garment_try_on_candidate",
            "Footwear": "footwear_placement",
            "Watches": "wrist_placement",
            "Eyewear": "face_placement",
            "Jewellery": "jewellery_placement",
            "Bags": "bag_placement",
            "Beauty_Personal_Care": "product_only",
        }.get(self.product_type, "unknown")
