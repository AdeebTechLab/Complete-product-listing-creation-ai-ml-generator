"""Local product segmentation with U2NetP ONNX and a deterministic fallback."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from app.core.config import Settings

logger = logging.getLogger(__name__)


class ProductSegmenter:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._session = None
        self._lock = threading.Lock()
        self._load_failed = False

    @property
    def _model_path(self) -> Path:
        configured = getattr(self._settings, "segmentation_model_path", "models/segmentation/u2netp.onnx")
        path = Path(configured)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        return path

    def _load(self):
        if self._session is not None or self._load_failed:
            return self._session
        with self._lock:
            if self._session is None and not self._load_failed:
                try:
                    if not self._model_path.is_file():
                        raise FileNotFoundError(self._model_path)
                    import onnxruntime as ort

                    options = ort.SessionOptions()
                    options.intra_op_num_threads = max(
                        1, getattr(self._settings, "local_inference_threads", 4)
                    )
                    options.inter_op_num_threads = 1
                    self._session = ort.InferenceSession(
                        str(self._model_path),
                        sess_options=options,
                        providers=["CPUExecutionProvider"],
                    )
                except Exception:  # noqa: BLE001 - fallback keeps studio usable
                    logger.exception("segmentation_model_load_failed_using_fallback")
                    self._load_failed = True
        return self._session

    def mask(self, image: Image.Image) -> Image.Image:
        """Return an L-mode alpha mask at the source image size."""
        rgb = image.convert("RGB")
        session = self._load()
        if session is not None:
            try:
                return self._u2net_mask(session, rgb)
            except Exception:  # noqa: BLE001
                logger.exception("segmentation_inference_failed_using_fallback")
        return self._background_colour_mask(rgb)

    @staticmethod
    def _u2net_mask(session, image: Image.Image) -> Image.Image:
        size = 320
        resized = image.resize((size, size), Image.Resampling.BILINEAR)
        array = np.asarray(resized, dtype=np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        array = (array - mean) / std
        batch = array.transpose(2, 0, 1)[None, :, :, :].astype(np.float32)
        input_name = session.get_inputs()[0].name
        output = session.run(None, {input_name: batch})[0]
        prediction = np.asarray(output[0, 0], dtype=np.float32)
        minimum = float(prediction.min())
        maximum = float(prediction.max())
        if maximum > minimum:
            prediction = (prediction - minimum) / (maximum - minimum)
        mask = Image.fromarray((prediction * 255).astype(np.uint8), mode="L")
        return mask.resize(image.size, Image.Resampling.BILINEAR)

    @staticmethod
    def _background_colour_mask(image: Image.Image) -> Image.Image:
        """Fallback for plain backgrounds when the ONNX model is unavailable."""
        array = np.asarray(image, dtype=np.float32)
        height, width = array.shape[:2]
        patch = max(4, min(height, width) // 20)
        corners = np.concatenate(
            [
                array[:patch, :patch].reshape(-1, 3),
                array[:patch, -patch:].reshape(-1, 3),
                array[-patch:, :patch].reshape(-1, 3),
                array[-patch:, -patch:].reshape(-1, 3),
            ]
        )
        background = np.median(corners, axis=0)
        distance = np.sqrt(np.sum((array - background) ** 2, axis=2))
        alpha = np.clip((distance - 18.0) / 55.0, 0.0, 1.0)
        mask = Image.fromarray((alpha * 255).astype(np.uint8), mode="L")
        return mask.filter(ImageFilter.GaussianBlur(radius=1.2))


def mask_quality(mask: Image.Image) -> dict:
    array = np.asarray(mask, dtype=np.float32) / 255.0
    area_ratio = float((array > 0.5).mean()) if array.size else 0.0
    bbox = mask.point(lambda value: 255 if value > 127 else 0).getbbox()
    return {
        "area_ratio": round(area_ratio, 4),
        "bbox": bbox,
        "usable": bool(bbox) and 0.015 <= area_ratio <= 0.96,
    }
