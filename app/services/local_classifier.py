"""Local ONNX product classifier and deterministic attribute extraction.

No network call and no API key are involved. The classifier was trained by
``training/train_classifier.py`` and exported to ONNX so the runtime only
needs ONNX Runtime, NumPy and Pillow.
"""

from __future__ import annotations

import asyncio
import io
import json
import logging
import threading
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from PIL import Image

from app.core.config import Settings
from app.core.exceptions import LocalModelUnavailableError, NoProductDetectedError
from app.models.image import ImagePayload
from app.models.product_facts import ProductFacts

logger = logging.getLogger(__name__)

DISPLAY_NAMES = {
    "Bags": "bag",
    "Beauty_Personal_Care": "beauty or personal-care product",
    "Clothing": "clothing item",
    "Eyewear": "eyewear",
    "Footwear": "footwear",
    "Jewellery": "jewellery item",
    "Watches": "watch",
}

NAMED_COLOURS: dict[str, tuple[int, int, int]] = {
    "black": (25, 25, 25),
    "white": (245, 245, 245),
    "grey": (128, 128, 128),
    "silver-coloured": (192, 192, 192),
    "gold-coloured": (201, 162, 39),
    "brown": (120, 72, 40),
    "beige": (210, 190, 160),
    "cream": (245, 235, 210),
    "red": (190, 35, 35),
    "maroon": (110, 25, 35),
    "pink": (230, 150, 175),
    "orange": (235, 125, 35),
    "yellow": (235, 205, 55),
    "green": (55, 140, 75),
    "olive": (115, 120, 60),
    "blue": (45, 90, 185),
    "navy": (30, 45, 95),
    "purple": (125, 70, 160),
    "turquoise": (55, 180, 175),
}


def _letterbox(image: Image.Image, size: int) -> Image.Image:
    image = image.convert("RGB")
    scale = min(size / image.width, size / image.height)
    new_size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    resized = image.resize(new_size, Image.Resampling.BILINEAR)
    canvas = Image.new("RGB", (size, size), (255, 255, 255))
    canvas.paste(resized, ((size - new_size[0]) // 2, (size - new_size[1]) // 2))
    return canvas


def _nearest_colour(rgb: np.ndarray) -> str:
    best_name = "multicolour"
    best_distance = float("inf")
    for name, value in NAMED_COLOURS.items():
        distance = float(np.sum((rgb.astype(float) - np.array(value, dtype=float)) ** 2))
        if distance < best_distance:
            best_distance = distance
            best_name = name
    return best_name


def extract_colours(image: Image.Image) -> tuple[str | None, str | None]:
    """Estimate dominant product colours while ignoring plain backgrounds."""
    small = image.convert("RGB").copy()
    small.thumbnail((160, 160), Image.Resampling.BILINEAR)
    pixels = np.asarray(small, dtype=np.int16).reshape(-1, 3)
    if len(pixels) == 0:
        return None, None
    # Catalogue/seller photos often have near-white or near-black backgrounds.
    # Keep those pixels only if removing them would leave too little product.
    luminance = pixels.mean(axis=1)
    saturation = pixels.max(axis=1) - pixels.min(axis=1)
    foreground = pixels[(luminance < 238) | (saturation > 28)]
    if len(foreground) < max(80, len(pixels) * 0.04):
        foreground = pixels
    # Quantize to 32-step bins and rank by frequency.
    quantized = (foreground // 32) * 32 + 16
    colours, counts = np.unique(quantized, axis=0, return_counts=True)
    order = np.argsort(-counts)
    names: list[str] = []
    for index in order:
        if counts[index] < len(foreground) * 0.06 and names:
            break
        name = _nearest_colour(colours[index])
        if name not in names:
            names.append(name)
        if len(names) == 2:
            break
    return (names[0] if names else None, names[1] if len(names) > 1 else None)


class LocalProductAnalyzer:
    """Classifier-backed analyzer with the same service boundary as Gemini."""

    is_local_analyzer = True

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._session = None
        self._config: dict | None = None
        self._lock = threading.Lock()
        self._slots = asyncio.Semaphore(max(1, getattr(settings, "local_max_concurrency", 2)))

    @property
    def _model_path(self) -> Path:
        configured = getattr(
            self._settings,
            "classifier_model_path",
            "models/classifier/visioncart_classifier_v1.onnx",
        )
        path = Path(configured)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        return path

    @property
    def _config_path(self) -> Path:
        return self._model_path.with_name("config.json")

    def _load(self):
        if self._session is not None and self._config is not None:
            return self._session, self._config
        with self._lock:
            if self._session is None or self._config is None:
                if not self._model_path.is_file() or not self._config_path.is_file():
                    raise LocalModelUnavailableError(
                        "The local product classifier is not installed. "
                        "Train it with training/train_classifier.py or restore models/classifier."
                    )
                try:
                    import onnxruntime as ort

                    options = ort.SessionOptions()
                    options.intra_op_num_threads = max(1, getattr(self._settings, "local_inference_threads", 4))
                    options.inter_op_num_threads = 1
                    self._session = ort.InferenceSession(
                        str(self._model_path),
                        sess_options=options,
                        providers=["CPUExecutionProvider"],
                    )
                    self._config = json.loads(self._config_path.read_text(encoding="utf-8"))
                except LocalModelUnavailableError:
                    raise
                except Exception as exc:  # noqa: BLE001 - translate provider errors
                    logger.exception("local_classifier_load_failed")
                    raise LocalModelUnavailableError(
                        "The local product classifier could not be loaded."
                    ) from exc
        return self._session, self._config

    def _predict_one(self, payload: ImagePayload) -> tuple[np.ndarray, Image.Image]:
        session, config = self._load()
        with Image.open(io.BytesIO(payload.data)) as source:
            image = source.convert("RGB")
        input_size = int(config.get("input_size", [176, 176])[0])
        boxed = _letterbox(image, input_size)
        array = np.asarray(boxed, dtype=np.float32) / 255.0
        mean = np.array(config.get("mean", [0.485, 0.456, 0.406]), dtype=np.float32)
        std = np.array(config.get("std", [0.229, 0.224, 0.225]), dtype=np.float32)
        array = (array - mean) / std
        batch = array.transpose(2, 0, 1)[None, :, :, :].astype(np.float32)
        input_name = session.get_inputs()[0].name
        logits = session.run(None, {input_name: batch})[0][0].astype(np.float64)
        temperature = float(config.get("temperature", 1.0)) or 1.0
        scaled = logits / temperature
        scaled -= scaled.max()
        probabilities = np.exp(scaled)
        probabilities /= probabilities.sum()
        return probabilities, image

    async def analyze(self, images: Sequence[ImagePayload]) -> ProductFacts:
        if not images:
            raise NoProductDetectedError()
        async with self._slots:
            results = await asyncio.to_thread(self._analyze_sync, list(images))
        return results

    def _analyze_sync(self, images: list[ImagePayload]) -> ProductFacts:
        _, config = self._load()
        classes = list(config["classes"])
        probability_rows: list[np.ndarray] = []
        decoded: list[Image.Image] = []
        for payload in images:
            probabilities, image = self._predict_one(payload)
            probability_rows.append(probabilities)
            decoded.append(image)
        mean_probabilities = np.mean(probability_rows, axis=0)
        order = np.argsort(-mean_probabilities)
        top_index = int(order[0])
        second_index = int(order[1]) if len(order) > 1 else top_index
        confidence = float(mean_probabilities[top_index])
        margin = confidence - float(mean_probabilities[second_index])
        product_type = classes[top_index]
        per_image_labels = [classes[int(np.argmax(row))] for row in probability_rows]
        disagreement = len(set(per_image_labels)) > 1
        reject_threshold = float(
            getattr(self._settings, "classifier_min_confidence", config.get("reject_threshold", 0.55))
        )
        margin_threshold = float(config.get("margin_threshold", 0.12))
        needs_review = confidence < reject_threshold or margin < margin_threshold or disagreement
        if confidence < 0.35:
            raise NoProductDetectedError(
                "The local classifier could not identify a supported product confidently. "
                "Please upload a clearer product photo or choose the category manually."
            )

        dominant, secondary = extract_colours(decoded[0])
        display = DISPLAY_NAMES.get(product_type, product_type.replace("_", " ").lower())
        if dominant:
            display_name = f"{dominant} {display}"
        else:
            display_name = display
        features: list[str] = []
        if dominant:
            features.append(f"{dominant.capitalize()} colour visible in the product photo")
        if secondary:
            features.append(f"{secondary.capitalize()} colour detail visible in the product photo")
        features.append(f"Product category detected as {product_type.replace('_', ' ')}")
        if needs_review:
            features.append("Category should be confirmed by the seller before publishing")

        warnings: list[str] = []
        for index, payload in enumerate(images, start=1):
            if payload.quality and payload.quality.is_poor:
                warnings.append(f"Image {index} appears {' and '.join(payload.quality.problems)}")

        return ProductFacts(
            product_type=product_type,
            display_name=display_name,
            confidence=round(confidence, 4),
            margin=round(margin, 4),
            needs_review=needs_review,
            dominant_colour=dominant,
            secondary_colour=secondary,
            features=features,
            probabilities={classes[i]: round(float(mean_probabilities[i]), 4) for i in range(len(classes))},
            per_image_labels=per_image_labels,
            quality_warnings=warnings,
        )
