import json
import unittest
from unittest.mock import AsyncMock
from PIL import Image
from tests.test_angle_upgrade import FakeProvider, image_bytes
from app.models.image import UploadedImage
from app.core.config import Settings
from app.services.image_service import ImageService
from app.services.related_images_service import RelatedImagesService
from app.services.studio import direction,crop
from app.core.exceptions import VisionServiceError

class StudioReview(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        config=Settings(gemini_api_key="stub",pollinations_api_key="",_env_file=None)
        self.provider=FakeProvider()
        self.service=RelatedImagesService(ImageService(config),self.provider,config)
        self.service._reviewer=AsyncMock()

    async def render(self, name="black dress shoes"):
        return await self.service.generate([UploadedImage(image_bytes())],name,view_mode="studio",angle_count=2)

    async def test_partial(self):
        self.service._reviewer.analyze.return_value=json.dumps({"views":[
            dict(index=0,match="no"),dict(index=1,match="yes",angle=True,box=[700,10,950,890])]})
        out=await self.render()
        self.assertEqual(len(out.images),1)
        self.assertIn("Similar",out.images[0].review_note)
        self.assertEqual(out.images[0].label,"Side profile")
        self.assertEqual(len(self.provider.prompts),2)
        self.assertEqual(self.service._reviewer.analyze.await_count,1)

    async def test_reject(self):
        self.service._reviewer.analyze.return_value='{"views":[{"index":0,"match":"no"},{"index":1,"match":"no"}]}'
        with self.assertRaisesRegex(VisionServiceError,"mismatch"):
            await self.render()

    async def test_fallback(self):
        self.service._reviewer.analyze.side_effect=['{"item":"black derby shoes"}',TimeoutError()]
        out=await self.render(None)
        self.assertTrue(all(x.review_note.startswith("Unverified") for x in out.images))
        self.assertTrue(all("suit trousers" in p for p in self.provider.prompts))

    def test_framing(self):
        im=Image.new("RGB",(736,1024))
        for box in ([790,160,948,830],[830,366,980,875]):
            out=crop(im,box)
            self.assertLess(out.height,550)
            self.assertGreater(out.width,out.height)
        for box in (None,[1,3,0,0],[10,-1,800,500]):
            self.assertIs(crop(im,box),im)

    def test_rules(self):
        for item,hint in [('shirt','chin'),('handbag','hip'),('sneakers','denim'),('watch','dial'),('necklace','neckline'),('perfume','No person'),('running shoes','tights'),('formal shoes','socks')]:
            self.assertIn(hint,direction("90 degrees",item,"auto","auto"))
