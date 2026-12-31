"""Offline tests: the real image service and a fake image provider."""
import asyncio
import base64
import io
import unittest

from PIL import Image
from app.core.config import Settings
from app.core.exceptions import VisionServiceError
from app.models.image import UploadedImage
from app.services.image_service import ImageService
from app.services.related_images_service import RelatedImagesService, select_variants


def image_bytes():
    out = io.BytesIO()
    Image.new("RGB", (320, 320), (50, 100, 150)).save(out, "JPEG")
    return out.getvalue()


class FakeProvider:
    def __init__(self, fail_side=False):
        self.prompts = []
        self.fail_side = fail_side

    async def generate_image(self, references, prompt):
        self.prompts.append(prompt)
        if self.fail_side and "true side-profile" in prompt:
            raise VisionServiceError()
        return image_bytes()


class AngleTests(unittest.IsolatedAsyncioTestCase):
    def service(self, provider, **settings):
        config = Settings(gemini_api_key="test", _env_file=None, **settings)
        return RelatedImagesService(ImageService(config), provider, config)

    def upload(self):
        return [UploadedImage(image_bytes(), "product.jpg", "image/jpeg")]

    async def test_three_distinct_views(self):
        provider = FakeProvider()
        result = await self.service(provider).generate(self.upload(), view_mode="angles", angle_count=3)
        self.assertEqual([i.label for i in result.images], ["Front three-quarter", "Side profile", "Rear three-quarter"])
        self.assertEqual(len(set(provider.prompts)), 3)
        self.assertTrue(all("Change the CAMERA viewpoint" in p for p in provider.prompts))
        for i in result.images:
            self.assertTrue(i.ai_generated)
            self.assertEqual(Image.open(io.BytesIO(base64.b64decode(i.data_base64))).format, "JPEG")

    async def test_two_angle_selection(self):
        result = await self.service(FakeProvider()).generate(self.upload(), view_mode="angles", angle_count=2)
        self.assertEqual(len(result.images), 2)

    async def test_partial_failure(self):
        result = await self.service(FakeProvider(fail_side=True)).generate(self.upload(), view_mode="angles", angle_count=3)
        self.assertEqual([i.label for i in result.images], ["Front three-quarter", "Rear three-quarter"])

    async def test_legacy_unchanged(self):
        result = await self.service(FakeProvider()).generate(self.upload())
        self.assertEqual([i.label for i in result.images], ["Studio view", "Alternate angle", "In context"])

    async def test_studio_modes(self):
        for mode in ("auto", "wearable", "product"):
            provider = FakeProvider()
            result = await self.service(provider).generate(self.upload(), view_mode="studio", angle_count=2, presentation=mode, model_style="female")
            self.assertEqual(len(result.images), 2)
            if mode == "product":
                self.assertTrue(all("No person" in p and "adult female model" not in p for p in provider.prompts))
            else:
                self.assertTrue(all("adult female model" in p for p in provider.prompts))
            self.assertEqual(len(set(provider.prompts)), 2)

    def test_config_cap(self):
        self.assertEqual(len(select_variants("angles", 3, 2)), 2)


if __name__ == "__main__":
    unittest.main()
