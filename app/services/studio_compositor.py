"""Product-locked studio photography compositing.

The uploaded product pixels are preserved. Only the background, placement and
shadow are created locally. This does not invent a new camera angle and does
not claim virtual try-on.
"""

from __future__ import annotations

import asyncio
import io
import logging
from collections.abc import Sequence

from PIL import Image, ImageFilter

from app.core.config import Settings
from app.core.exceptions import LocalModelUnavailableError
from app.models.image import ImagePayload
from app.services.segmentation import ProductSegmenter, mask_quality

logger = logging.getLogger(__name__)

BACKGROUNDS: tuple[tuple[str, tuple[int, int, int], tuple[int, int, int]], ...] = (
    ("Studio composite - white", (252, 252, 250), (232, 234, 230)),
    ("Studio composite - warm grey", (244, 241, 235), (214, 209, 198)),
    ("Studio composite - soft sage", (238, 245, 239), (205, 220, 208)),
)


class LocalStudioCompositor:
    is_local_compositor = True
    def __init__(self, settings: Settings, segmenter: ProductSegmenter | None = None) -> None:
        self._settings = settings
        self._segmenter = segmenter or ProductSegmenter(settings)
        self._slots = asyncio.Semaphore(max(1, getattr(settings, "local_max_concurrency", 2)))

    async def compose(
        self,
        references: Sequence[ImagePayload],
        *,
        variant_index: int,
        detected_item: str | None = None,
    ) -> bytes:
        if not references:
            raise LocalModelUnavailableError("No product image was supplied for studio compositing.")
        # Use distinct uploaded views first. If only one view exists, later
        # variants are honest background variants of that same view.
        payload = references[variant_index % len(references)]
        async with self._slots:
            return await asyncio.to_thread(self._compose_sync, payload, variant_index)

    def _compose_sync(self, payload: ImagePayload, variant_index: int) -> bytes:
        with Image.open(io.BytesIO(payload.data)) as source:
            image = source.convert("RGB")
        mask = self._segmenter.mask(image)
        quality = mask_quality(mask)
        if not quality["usable"]:
            logger.warning("segmentation_mask_unusable", extra=quality)
            # Preserve the original photo rather than silently producing a
            # broken cutout. The caller still labels it as an edited image.
            cutout = image.convert("RGBA")
        else:
            cutout = image.convert("RGBA")
            cutout.putalpha(mask)
            bbox = quality["bbox"]
            if bbox:
                pad = max(8, int(max(image.size) * 0.03))
                left = max(0, bbox[0] - pad)
                top = max(0, bbox[1] - pad)
                right = min(image.width, bbox[2] + pad)
                bottom = min(image.height, bbox[3] + pad)
                cutout = cutout.crop((left, top, right, bottom))

        canvas_size = int(getattr(self._settings, "generated_image_max_edge", 1024))
        canvas_size = max(512, min(canvas_size, 1536))
        _, top_colour, bottom_colour = BACKGROUNDS[variant_index % len(BACKGROUNDS)]
        canvas = self._background(canvas_size, top_colour, bottom_colour)

        max_product = int(canvas_size * 0.78)
        product = cutout.copy()
        product.thumbnail((max_product, max_product), Image.Resampling.LANCZOS)
        x = (canvas_size - product.width) // 2
        y = int(canvas_size * 0.52) - product.height // 2
        y = max(int(canvas_size * 0.08), min(y, canvas_size - product.height - int(canvas_size * 0.08)))

        # Soft contact shadow derived from the product alpha mask.
        shadow = Image.new("RGBA", product.size, (35, 40, 38, 0))
        shadow_alpha = product.getchannel("A").point(lambda value: int(value * 0.28))
        shadow.putalpha(shadow_alpha.filter(ImageFilter.GaussianBlur(radius=max(6, canvas_size // 90))))
        canvas.alpha_composite(shadow, (x, min(canvas_size - shadow.height, y + int(canvas_size * 0.025))))
        canvas.alpha_composite(product, (x, y))

        output = io.BytesIO()
        canvas.convert("RGB").save(output, format="JPEG", quality=90, optimize=True)
        return output.getvalue()

    @staticmethod
    def _background(
        size: int,
        top: tuple[int, int, int],
        bottom: tuple[int, int, int],
    ) -> Image.Image:
        gradient = Image.new("RGB", (1, size))
        for y in range(size):
            ratio = y / max(size - 1, 1)
            # Slight horizon/floor transition in the lower third.
            if ratio > 0.72:
                ratio = 0.72 + (ratio - 0.72) * 1.35
            colour = tuple(int(top[i] + (bottom[i] - top[i]) * min(ratio, 1.0)) for i in range(3))
            gradient.putpixel((0, y), colour)
        return gradient.resize((size, size)).convert("RGBA")
