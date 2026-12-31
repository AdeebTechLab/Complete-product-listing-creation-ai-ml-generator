import unittest

from app.models.enums import Marketplace
from app.models.extras import ExpandDescriptionRequest
from app.prompts.listing_prompt import build_listing_prompt
from app.prompts.description_prompt import build_expand_prompt

class MarketplaceTests(unittest.TestCase):
    def test_generic_backward_compatible(self):
        self.assertEqual(build_listing_prompt(1), build_listing_prompt(1, platform=Marketplace.GENERIC))

    def test_marketplace_presets(self):
        for p in Marketplace:
            prompt = build_listing_prompt(1, platform=p)
            self.assertIn("Maximum 70 characters", prompt)
            self.assertIn("Hallucination prevention", prompt)
            if p is not Marketplace.GENERIC:
                self.assertIn(f"Marketplace editorial preset: {p.value}", prompt)

    def test_retry_retains_platform(self):
        prompt = build_listing_prompt(2, ["dark"], "Fix output", Marketplace.EBAY)
        self.assertIn("eBay", prompt)
        self.assertIn("Fix output", prompt)
        self.assertIn("dark", prompt)

    def test_expansion_retains_platform(self):
        req = ExpandDescriptionRequest(
            platform=Marketplace.ETSY, detected_item="Bag", category="Fashion",
            condition_estimate="Unable to Determine", suggested_title="Black backpack",
            suggested_description="Black backpack pictured with a front pocket."
        )
        self.assertIn("Marketplace editorial preset: Etsy", build_expand_prompt(req))
        self.assertIn("Never infer handmade", build_expand_prompt(req))

if __name__ == "__main__":
    unittest.main()
