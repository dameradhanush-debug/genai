from __future__ import annotations

import base64

import httpx

from providers.base import AdapterResult, OpenAICompatibleAdapter, ProviderError


class XAIAdapter(OpenAICompatibleAdapter):
    """xAI Grok adapter (Text, Vision, Image Generation)."""

    async def generate_image(self, model: str, prompt: str) -> AdapterResult:
        try:
            async with httpx.AsyncClient(timeout=max(self.timeout_seconds(), 90.0)) as client:
                resp = await client.post(
                    f"{self.base_url}/images/generations",
                    headers=self._headers(),
                    json={"model": model, "prompt": prompt, "response_format": "b64_json"},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("xAI image generation timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        item = resp.json()["data"][0]
        img_bytes = base64.b64decode(item["b64_json"])
        return AdapterResult(
            output_text=f"Generated image via xAI ({model}).",
            media_bytes=img_bytes,
            media_mime="image/png",
            usage_units=1.0,
            unit_type="images",
        )
