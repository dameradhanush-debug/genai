from __future__ import annotations

from providers.base import OpenAICompatibleAdapter


class OpenRouterAdapter(OpenAICompatibleAdapter):
    """OpenRouter aggregator adapter with dynamic model listing across 200+ models."""

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.require_key()}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:5173",
            "X-Title": "PolyGen Hackathon Portal",
        }
