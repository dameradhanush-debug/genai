from __future__ import annotations

from typing import Optional

import httpx

from providers.base import AdapterResult, BaseProviderAdapter, ProviderError
from schemas import ModelInfo


class CohereAdapter(BaseProviderAdapter):
    """Cohere v2 Chat API adapter."""

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.require_key()}",
            "Content-Type": "application/json",
        }

    async def _fetch_models_from_api(self) -> list[ModelInfo]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get("https://api.cohere.com/v1/models", headers=self._headers())
            if resp.status_code != 200:
                return []
            models = resp.json().get("models", [])
        return [
            ModelInfo(
                id=m["name"],
                provider_id=self.id,
                name=m["name"],
                tasks=self._infer_tasks_for_model(m["name"]),
                source="api",
            )
            for m in models[:40]
            if m.get("name")
        ]

    async def generate_text(
        self, model: str, prompt: str, system_prompt: Optional[str] = None
    ) -> AdapterResult:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds()) as client:
                resp = await client.post(
                    f"{self.base_url}/chat",
                    headers=self._headers(),
                    json={"model": model, "messages": messages},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("Cohere request timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        data = resp.json()
        parts = data.get("message", {}).get("content", [])
        text = "".join(p.get("text", "") for p in parts if p.get("type") == "text")
        tokens = data.get("usage", {}).get("tokens", {}) or {}
        in_tok = int(tokens.get("input_tokens", 0))
        out_tok = int(tokens.get("output_tokens", 0))
        return AdapterResult(
            output_text=text.strip(),
            input_tokens=in_tok,
            output_tokens=out_tok,
            usage_units=float(in_tok + out_tok),
            unit_type="tokens",
        )
