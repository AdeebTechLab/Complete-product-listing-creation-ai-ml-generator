"""Deterministic, fact-constrained marketplace listing generation.

This replaces the Gemini text path in local mode. It only restates facts from
``ProductFacts`` or seller-edited listing fields; it does not invent brand,
material, size, condition, warranty or specifications.
"""

from __future__ import annotations

import re

from app.models.enums import Category, Condition, Marketplace
from app.models.extras import ExpandDescriptionRequest
from app.models.listing import ListingResponse
from app.models.product_facts import ProductFacts

CATEGORY_MAP = {
    "Bags": Category.FASHION,
    "Beauty_Personal_Care": Category.BEAUTY_AND_PERSONAL_CARE,
    "Clothing": Category.FASHION,
    "Eyewear": Category.FASHION,
    "Footwear": Category.FASHION,
    "Jewellery": Category.FASHION,
    "Watches": Category.FASHION,
}

TAG_MAP = {
    "Bags": ["bag", "handbag", "shoulder bag", "carry bag", "fashion accessory"],
    "Beauty_Personal_Care": ["beauty product", "personal care", "cosmetic", "beauty essential", "self care"],
    "Clothing": ["clothing", "apparel", "outfit", "fashion wear", "garment"],
    "Eyewear": ["eyewear", "sunglasses", "glasses", "fashion accessory", "eye accessory"],
    "Footwear": ["footwear", "shoes", "fashion footwear", "casual shoes", "shoe style"],
    "Jewellery": ["jewellery", "jewelry", "fashion jewellery", "accessory", "jewellery style"],
    "Watches": ["watch", "wrist watch", "fashion watch", "timepiece", "watch style"],
}


def _title_case(text: str) -> str:
    return " ".join(word.capitalize() for word in text.split())


def build_listing(facts: ProductFacts, platform: Marketplace = Marketplace.GENERIC) -> ListingResponse:
    display = facts.display_name.strip()
    title = _title_case(display)
    if platform in {Marketplace.AMAZON, Marketplace.SHOPIFY}:
        title = f"{title} for Everyday Style"
    elif platform == Marketplace.DARAZ:
        title = f"{title} - Fashion Product"
    elif platform == Marketplace.ETSY:
        title = f"{title} - Distinctive Style"
    title = title[:70].rstrip(" -")

    colour_text = f" The dominant visible colour is {facts.dominant_colour}." if facts.dominant_colour else ""
    article = "An" if (facts.secondary_colour or "")[:1].lower() in "aeiou" else "A"
    secondary_text = (
        f" {article} {facts.secondary_colour} colour detail is also visible."
        if facts.secondary_colour
        else ""
    )
    review_text = (
        " The detected category should be confirmed by the seller before publishing."
        if facts.needs_review
        else ""
    )
    description = (
        f"{_title_case(display)} shown in the product photographs.{colour_text}{secondary_text} "
        "Please review the photographs for the visible design and details before purchase. "
        "Condition, size, material and other specifications should be confirmed by the seller."
        f"{review_text}"
    )[:2000]

    tags = list(TAG_MAP.get(facts.product_type, ["product", "marketplace item", "online shopping", "seller listing", "product photo"]))
    if facts.dominant_colour:
        tags.insert(0, f"{facts.dominant_colour} {tags[0]}")
    # ListingResponse normalizes/dedupes and caps at eight; keep at least five.
    tags = list(dict.fromkeys(tags))[:8]
    while len(tags) < 5:
        tags.append(f"product listing {len(tags) + 1}")

    return ListingResponse(
        detected_item=_title_case(display)[:120],
        category=CATEGORY_MAP.get(facts.product_type, Category.FASHION),
        condition_estimate=Condition.UNABLE_TO_DETERMINE,
        suggested_title=title,
        suggested_description=description,
        extracted_features=facts.features[:10],
        tags=tags,
        product_type=facts.product_type,
        confidence=facts.confidence,
        needs_review=facts.needs_review,
    )


def expand_description(request: ExpandDescriptionRequest) -> str:
    """Expand only seller-supplied/verified listing facts."""
    features = [feature.strip().rstrip(".") for feature in request.extracted_features if feature.strip()]
    feature_sentence = ""
    if features:
        feature_sentence = " Visible details noted for this item include " + "; ".join(features) + "."
    tags = [tag.strip() for tag in request.tags if tag.strip()]
    tag_sentence = ""
    if tags:
        tag_sentence = " Search terms associated with the listing are " + ", ".join(tags[:8]) + "."
    condition_sentence = (
        " The condition could not be verified from the photographs alone, so the seller should confirm it before publishing."
        if request.condition_estimate == Condition.UNABLE_TO_DETERMINE
        else f" The seller-listed condition is {request.condition_estimate.value}."
    )
    platform_sentence = {
        Marketplace.AMAZON: " The listing is written in a clear, product-first style for marketplace shoppers.",
        Marketplace.EBAY: " The listing emphasizes the visible item details and clearly states uncertainty where information is not verified.",
        Marketplace.SHOPIFY: " The listing is written in a natural storefront style while keeping the product details factual.",
        Marketplace.DARAZ: " The listing uses clear, accessible wording so shoppers can quickly understand the visible product details.",
        Marketplace.ETSY: " The listing focuses on the observable style and design shown in the photographs.",
        Marketplace.FACEBOOK: " The listing uses direct, buyer-friendly wording based on the visible product details.",
        Marketplace.GENERIC: " The listing is based on the visible product details supplied for review.",
    }[request.platform]

    text = (
        f"{request.suggested_description.strip()}{feature_sentence}{tag_sentence}"
        f"{condition_sentence}{platform_sentence} "
        "Please review all photographs and listing details carefully before purchase. "
        "Any size, material, brand or specification information not stated in this listing "
        "should be confirmed directly with the seller."
    )
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) < 200:
        text += (
            " The seller should review the title, description, category and search tags before publishing "
            "so that the final listing accurately represents the item being offered."
        )
    return text[:4000]
