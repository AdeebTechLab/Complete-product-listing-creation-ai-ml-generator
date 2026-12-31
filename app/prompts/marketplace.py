"""Editorial presets, not official marketplace policy or upload certification."""
from app.models.enums import Marketplace

STYLES = {
    Marketplace.GENERIC: "Product-first, neutral, concise catalog copy.",
    Marketplace.AMAZON: "Lead with the product type and visible distinguishing attributes. Use factual, searchable product terminology. Keep features as concise benefit-aware bullets without claiming unverified performance.",
    Marketplace.EBAY: "Lead with the identifiable item and visible brand or model only if confirmed by the photo. Emphasize clearly visible condition details; state uncertainty rather than making assumptions.",
    Marketplace.SHOPIFY: "Write natural storefront copy with an inviting but factual opening, followed by concise visible features and a sensible use context.",
    Marketplace.DARAZ: "Write clear, accessible catalog copy, lead with item type and visible color or design, and highlight practical observable features.",
    Marketplace.ETSY: "Emphasize observable style, color, design and material when clearly visible. Never infer handmade, vintage, artisan, personalized or sustainable status, or marketplace eligibility.",
    Marketplace.FACEBOOK: "Use a short conversational title and direct, buyer-friendly copy. If condition is unknown, acknowledge it. Do not invent pickup, location, negotiation or delivery details.",
}

def marketplace_instruction(platform: Marketplace, *, expansion: bool = False) -> str:
    platform = Marketplace(platform)
    if platform is Marketplace.GENERIC:
        return ""
    constraints = (
        "Keep the output to the expanded-description JSON schema and follow all factual constraints."
        if expansion else
        "All factual evidence rules, JSON keys, 70-character title cap, neutral condition rules and tag limits below still apply."
    )
    return (
        f"\n## Marketplace editorial preset: {platform.value}\n"
        f"{STYLES[platform]}\n"
        "This is a writing-style preset only. Do not imply marketplace approval, "
        f"ranking or compliance. {constraints}\n"
    )
