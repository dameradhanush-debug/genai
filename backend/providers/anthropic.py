from __future__ import annotations

import base64
from typing import Optional

import httpx

from providers.base import AdapterResult, BaseProviderAdapter, ProviderError
from schemas import ModelInfo


class AnthropicAdapter(BaseProviderAdapter):
    """Anthropic Claude Messages API adapter (Text & Vision)."""

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self.require_key(),
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

    async def _fetch_models_from_api(self) -> list[ModelInfo]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{self.base_url}/models", headers=self._headers())
            if resp.status_code != 200:
                return []
            items = resp.json().get("data", [])
        return [
            ModelInfo(
                id=m["id"],
                provider_id=self.id,
                name=m.get("display_name", m["id"]),
                tasks=self._infer_tasks_for_model(m["id"]),
                source="api",
            )
            for m in items
            if m.get("id")
        ]

    async def generate_text(
        self, model: str, prompt: str, system_prompt: Optional[str] = None
    ) -> AdapterResult:
        body: dict = {
            "model": model,
            "max_tokens": 1024,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_prompt:
            body["system"] = system_prompt
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds()) as client:
                resp = await client.post(
                    f"{self.base_url}/messages", headers=self._headers(), json=body
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("Anthropic request timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        data = resp.json()
        text = "".join(c.get("text", "") for c in data.get("content", []) if c.get("type") == "text")
        usage = data.get("usage", {})
        in_tok = int(usage.get("input_tokens", 0))
        out_tok = int(usage.get("output_tokens", 0))
        return AdapterResult(
            output_text=text.strip(),
            input_tokens=in_tok,
            output_tokens=out_tok,
            usage_units=float(in_tok + out_tok),
            unit_type="tokens",
        )

    async def analyze_image(
        self, model: str, image_bytes: bytes, mime_type: str, prompt: str
    ) -> AdapterResult:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        body = {
            "model": model,
            "max_tokens": 1024,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": mime_type or "image/png",
                                "data": b64,
                            },
                        },
                        {"type": "text", "text": prompt or "Describe this image in detail."},
                    ],
                }
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds()) as client:
                resp = await client.post(
                    f"{self.base_url}/messages", headers=self._headers(), json=body
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("Anthropic vision request timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        data = resp.json()
        text = "".join(c.get("text", "") for c in data.get("content", []) if c.get("type") == "text")
        usage = data.get("usage", {})
        in_tok = int(usage.get("input_tokens", 0))
        out_tok = int(usage.get("output_tokens", 0))
        return AdapterResult(
            output_text=text.strip(),
            input_tokens=in_tok,
            output_tokens=out_tok,
            usage_units=float(in_tok + out_tok),
            unit_type="tokens",
        )
