import asyncio
import io

import pytest
from PIL import Image
from pydantic import ValidationError

from app.core.config import Settings
from app.models.enums import Category, Condition, Marketplace
from app.models.extras import ExpandDescriptionRequest
from app.models.image import ImagePayload
from app.models.product_facts import ProductFacts
from app.services.description_service import DescriptionService
from app.services.guardrails import check_guardrails
from app.services.studio_compositor import LocalStudioCompositor
from app.services.template_listing import build_listing
from tests.helpers import jpeg_bytes


def facts(product_type: str) -> ProductFacts:
    return ProductFacts(
        product_type=product_type,
        display_name=f"black {product_type.replace('_', ' ').lower()}",
        confidence=0.91,
        margin=0.72,
        needs_review=False,
        dominant_colour="black",
        features=["Black colour visible in the product photo"],
    )


def test_local_settings_require_no_api_key():
    settings = Settings(_env_file=None)
    assert settings.ai_provider == "local"
    assert settings.gemini_api_key is None


def test_gemini_mode_requires_key():
    with pytest.raises(ValidationError):
        Settings(ai_provider="gemini", _env_file=None)


@pytest.mark.parametrize(
    "product_type",
    ["Bags", "Beauty_Personal_Care", "Clothing", "Eyewear", "Footwear", "Jewellery", "Watches"],
)
def test_template_listing_for_every_local_class(product_type):
    listing = build_listing(facts(product_type), Marketplace.DARAZ)
    assert listing.product_type == product_type
    assert listing.confidence == 0.91
    assert listing.condition_estimate == Condition.UNABLE_TO_DETERMINE
    assert 5 <= len(listing.tags) <= 8
    assert len(listing.suggested_title) <= 70
    check_guardrails(listing)
    if product_type == "Beauty_Personal_Care":
        assert listing.category == Category.BEAUTY_AND_PERSONAL_CARE


def test_category_routes_prevent_footwear_garment_try_on():
    assert facts("Footwear").route == "footwear_placement"
    assert facts("Watches").route == "wrist_placement"
    assert facts("Beauty_Personal_Care").route == "product_only"
    assert facts("Clothing").route == "garment_try_on_candidate"


def test_local_description_expansion_uses_only_supplied_facts():
    request = ExpandDescriptionRequest(
        platform=Marketplace.GENERIC,
        detected_item="Black Footwear",
        category=Category.FASHION,
        condition_estimate=Condition.UNABLE_TO_DETERMINE,
        suggested_title="Black Footwear",
        suggested_description="Black footwear shown in the product photographs.",
        extracted_features=["Black colour visible"],
        tags=["black shoes", "footwear"],
    )
    service = DescriptionService(None, Settings(_env_file=None))
    result = asyncio.run(service.expand(request))
    assert len(result.long_description) >= 200
    assert "warranty" not in result.long_description.lower()


def test_local_studio_compositor_preserves_product_and_creates_image(tmp_path):
    settings = Settings(
        _env_file=None,
        segmentation_model_path=str(tmp_path / "missing-u2netp.onnx"),
        generated_image_max_edge=512,
    )
    compositor = LocalStudioCompositor(settings)
    payload = ImagePayload(data=jpeg_bytes(size=(300, 300), color=(20, 20, 20)), mime_type="image/jpeg")
    raw = asyncio.run(compositor.compose([payload], variant_index=0))
    with Image.open(io.BytesIO(raw)) as image:
        assert image.size == (512, 512)
        assert image.mode == "RGB"
