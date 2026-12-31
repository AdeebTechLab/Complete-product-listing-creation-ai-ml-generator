
"""Quest-funded reference-conditioned image generation."""

import base64
import httpx

from app.core.exceptions import (
    VisionConfigurationError,
    VisionServiceError,
    VisionRateLimitError,
    VisionTimeoutError,
)


class PollinationsService:

    ALLOWED_MODELS = {
        "black-forest-labs/flux.2-klein-4b",
        "microsoft/mai-image-2.7-flash",
    }

    def __init__(self, settings):
        self.settings = settings

    async def generate_image(self, references, prompt):

        key = self.settings.pollinations_api_key.get_secret_value()

        if not key:
            raise VisionConfigurationError(
                "Set POLLINATIONS_API_KEY in .env."
            )

        if not references:
            raise VisionConfigurationError(
                "Reference image is required."
            )

        model = self.settings.pollinations_image_model.strip()

        if not model:
            model = "black-forest-labs/flux.2-klein-4b"

        if model not in self.ALLOWED_MODELS:
            raise VisionConfigurationError(
                "Selected model is not allowed."
            )

        headers = {
            "Authorization": f"Bearer {key}"
        }

        try:
            async with httpx.AsyncClient(
                base_url="https://gen.pollinations.ai",
                headers=headers,
                timeout=self.settings.image_gen_timeout,
            ) as client:

                ref = references[0]

                response = await client.post(
                    "/v1/images/edits",
                    data={
                        "model": model,
                        "prompt": prompt,
                        "n": "1",
                        "response_format": "b64_json",
                    },
                    files=[
                        (
                            "image",
                            (
                                "reference.jpg",
                                ref.data,
                                ref.mime_type,
                            ),
                        )
                    ],
                )

                print(
                    "[Pollinations]",
                    model,
                    "HTTP",
                    response.status_code,
                )

                if response.status_code == 429:
                    raise VisionRateLimitError(
                        "Pollinations quota reached."
                    )

                if response.status_code in (401, 402, 403):
                    raise VisionConfigurationError(
                        "Check Pollinations API key or Quest balance."
                    )

                if response.status_code >= 400:
                    print(
                        "[Pollinations Error]",
                        response.text[:500],
                    )
                    raise VisionServiceError(
                        f"Image generation failed: HTTP {response.status_code}"
                    )

                result = response.json()

                return base64.b64decode(
                    result["data"][0]["b64_json"],
                    validate=True,
                )

        except httpx.TimeoutException as exc:
            raise VisionTimeoutError(
                "Pollinations request timed out."
            ) from exc

        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
        ) as exc:
            raise VisionServiceError(
                "Pollinations returned an unusable response."
            ) from exc
