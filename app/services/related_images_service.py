"""Generates a few AI "related" pictures from the user's product photo(s).

Honesty rules baked in: every generated image carries a visible "AI-generated" label and
the response carries a notice. Individual failures are tolerated (partial results are
returned); only when every image fails does the call fail.
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
from app.services import studio as photo
from collections.abc import Sequence
from typing import TYPE_CHECKING, Literal

from PIL import Image, ImageDraw, ImageFont

from app.core.config import Settings
from app.core.exceptions import AppError, InvalidImageError, VisionServiceError
from app.models.extras import RelatedImage, RelatedImagesResponse
from app.models.image import ImagePayload, UploadedImage
from app.services.image_service import ImageService
if TYPE_CHECKING:
    from app.services.vision_service import ImageGenProvider

logger = logging.getLogger(__name__)

MAX_REFERENCES = 3
LABEL_TEXT = "AI-generated"

# (label, scene instruction)
VARIANTS: tuple[tuple[str, str], ...] = (
    ("Studio view", "a clean studio product shot on a plain light background with a soft shadow, item centred"),
    ("Alternate angle", "the same item seen from a different, natural three-quarter angle on a neutral background"),
    ("In context", "a tasteful, realistic everyday setting where the item is clearly the main subject"),
)

# Camera viewpoints are intentionally different; these are imagined illustrations,
# not evidence of actual unseen faces of the product.
ANGLE_VARIANTS: tuple[tuple[str, str], ...] = (
    ("Front three-quarter", "a front three-quarter camera view (roughly 45 degrees around the product), showing the front and one adjacent side; plain neutral studio background"),
    ("Side profile", "a true side-profile camera view (roughly 90 degrees from the front), clearly showing the product silhouette; same neutral studio background and lighting"),
    ("Rear three-quarter", "a rear three-quarter camera view (roughly 135 degrees around the product), showing the back and opposite side; same neutral studio background and lighting; leave unseen markings, ports and accessories unspecified rather than inventing them"),
)

def build_angle_prompt(scene: str, item_name: str | None) -> str:
    return build_image_prompt(scene, item_name) + (
        "\nChange the CAMERA viewpoint, not the product. Keep the entire product in frame. "
        "Create a single image, not a collage, and preserve all reference-supported details. "
        "If unseen geometry must be approximated, keep it generic; never invent a brand, "
        "serial number, specification, ports, buttons, damage, or accessories. "
        "This is a conceptual AI illustration, not a verified image of the real unseen surfaces."
    )

build_studio_prompt = photo.direction

def select_variants(mode: Literal["related", "angles", "studio"], count: int | None, max_count: int):
    if mode in ("angles", "studio"):
        return ANGLE_VARIANTS[: min(count or 3, max_count)]
    return VARIANTS[:max_count]


def build_image_prompt(scene: str, item_name: str | None) -> str:
    name = f' (a "{item_name}")' if item_name else ""
    return (
        f"Using the reference photo(s) of one product{name}, create a new realistic product image: {scene}.\n"
        "The item must be the SAME product: same shape, proportions, colour, material and any visible markings.\n"
        "Do NOT add text, captions, watermarks, logos, price tags, people, extra accessories, "
        "or features that are not visible in the reference. Do not change the product.\n"
        "Return only the image."
    )


class RelatedImagesService:
    def __init__(self, image_service: ImageService, generator: ImageGenProvider, settings: Settings) -> None:
        self._images = image_service
        self._generator = generator
        self._settings = settings
        self._slots = asyncio.Semaphore(1)
        self._reviewer = None
        if settings.pollinations_api_key.get_secret_value().strip() and settings.gemini_api_key.get_secret_value().strip():
            from app.services.vision_service import VisionService
            self._reviewer = VisionService(settings)

    async def generate(
        self, uploads: Sequence[UploadedImage], item_name: str | None = None,
        *, view_mode: Literal["related", "angles", "studio"] = "related", angle_count: int | None = None,
        presentation: Literal["auto", "wearable", "product"] = "auto",
        model_style: Literal["auto", "male", "female"] = "auto"
    ) -> RelatedImagesResponse:
        deadline = asyncio.get_running_loop().time() + self._settings.request_timeout - 4
        references = await self._prepare(uploads)
        variants = select_variants(view_mode, angle_count, self._settings.related_image_count)
        name = (item_name or "").strip()[:120] or None

        if view_mode == "studio" and not name and self._reviewer:
            name = await photo.identify(self._reviewer, references[0])
        results = await asyncio.gather(
            *(self._one(references, label, scene, name, angles=view_mode == "angles", studio=view_mode == "studio", presentation=presentation, model_style=model_style) for label, scene in variants),
            return_exceptions=True,
        )
        views = [r for r in results if isinstance(r, tuple)]
        checks = {}
        if views and view_mode == "studio":
            remaining = deadline - asyncio.get_running_loop().time()
            checks = await photo.review(self._reviewer, references[0], views, min(25,remaining))
        images = []
        rejected = 0
        for i,(label,raw) in enumerate(views):
            review = checks.get(i,{})
            if review.get("match") == "no":
                rejected += 1
                continue
            note = ""
            box = None
            if view_mode == "studio":
                note = "Unverified · Compare with original"
                if review.get("match") == "yes":
                    box = review.get("box")
                    note = "AI check · Similar appearance" if review.get("angle") is True else "Check camera angle"
                elif review:
                    note = "Check product details"
            try:
                jpeg = await asyncio.to_thread(self._finalize, raw, box)
            except VisionServiceError:
                continue
            images.append(RelatedImage(label=label, review_note=note, data_base64=base64.b64encode(jpeg).decode("ascii")))
        errors = [r for r in results if isinstance(r, BaseException)]
        logger.info("related_images_done", extra={"requested": len(variants), "succeeded": len(images)})

        if not images:
            if rejected:
                raise VisionServiceError("AI review flagged a product mismatch. No usable views left. Check the product name and reference before spending more credits.")
            first = next((e for e in errors if isinstance(e, AppError)), None)
            raise first or VisionServiceError()
        return RelatedImagesResponse(images=images)

    # ---------------------------------------------------------------- internals
    async def _prepare(self, uploads: Sequence[UploadedImage]) -> list[ImagePayload]:
        if not uploads:
            raise InvalidImageError("At least one image is required.")
        limit = self._settings.max_images_per_request
        if len(uploads) > limit:
            raise InvalidImageError(f"Too many images: {len(uploads)} uploaded, maximum is {limit}.")
        payloads = [await asyncio.to_thread(self._images.process, u) for u in uploads[:MAX_REFERENCES]]
        return payloads

    async def _one(
        self, references: list[ImagePayload], label: str, scene: str, item_name: str | None, *, angles: bool = False, studio: bool = False, presentation: str = "auto", model_style: str = "auto"
    ) -> tuple[str, bytes]:
        async with self._slots:
            prompt = (build_studio_prompt(scene, item_name, presentation, model_style) if studio else
                      build_angle_prompt(scene, item_name) if angles else build_image_prompt(scene, item_name))
            raw = await self._generator.generate_image(references, prompt)
        return label, raw

    def _finalize(self, raw: bytes, box=None) -> bytes:
        """Decode, bound the size, burn in the AI label, re-encode as JPEG."""
        try:
            with Image.open(io.BytesIO(raw)) as src:
                if src.width*src.height > 24_000_000:
                    raise ValueError("Oversized render")
                src.load()
                image = src.convert("RGB")
        except Exception as exc:  # noqa: BLE001 - any decode problem = unusable output
            logger.warning("generated_image_unreadable", extra={"error_type": type(exc).__name__})
            raise VisionServiceError() from exc

        image = photo.crop(image, box)
        edge = self._settings.generated_image_max_edge
        image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
        if self._settings.watermark_generated_images:
            image = _stamp(image)
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=93, optimize=True)
        return out.getvalue()


def _stamp(image: Image.Image) -> Image.Image:
    size = max(14, min(image.size) // 32)
    try:
        font = ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow
        font = ImageFont.load_default()
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    pad = max(6, size // 2)
    left, top, right, bottom = draw.textbbox((0, 0), LABEL_TEXT, font=font)
    w, h = right - left, bottom - top
    x0, y1 = pad, image.height - pad
    box = (x0, y1 - h - pad, x0 + w + 2 * pad, y1)
    draw.rounded_rectangle(box, radius=pad, fill=(15, 18, 38, 190))
    draw.text((x0 + pad - left, y1 - h - pad // 2 - top), LABEL_TEXT, font=font, fill=(255, 255, 255, 255))
    return Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
