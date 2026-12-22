from __future__ import annotations

from typing import Optional

import httpx

from providers.base import AdapterResult, BaseProviderAdapter, ProviderError


class HuggingFaceAdapter(BaseProviderAdapter):
    """Hugging Face Inference Router adapter (Text, STT, TTS, Image Gen, Video Gen)."""

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.require_key()}"}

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
                    "https://router.huggingface.co/v1/chat/completions",
                    headers={**self._headers(), "Content-Type": "application/json"},
                    json={"model": model, "messages": messages, "max_tokens": 800},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("Hugging Face chat timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        data = resp.json()
        text = data["choices"][0]["message"]["content"] or ""
        usage = data.get("usage", {}) or {}
        in_tok = int(usage.get("prompt_tokens", 0))
        out_tok = int(usage.get("completion_tokens", 0))
        return AdapterResult(
            output_text=text.strip(),
            input_tokens=in_tok,
            output_tokens=out_tok,
            usage_units=float(in_tok + out_tok),
            unit_type="tokens",
        )

    async def transcribe_audio(
        self,
        model: str,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        mime_type: str = "audio/wav",
    ) -> AdapterResult:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds()) as client:
                resp = await client.post(
                    f"{self.base_url}/{model}",
                    headers={**self._headers(), "Content-Type": mime_type or "audio/wav"},
                    content=audio_bytes,
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("Hugging Face STT timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        return AdapterResult(
            output_text=resp.json().get("text", "").strip(),
            usage_units=0.5,
            unit_type="minutes",
        )

    async def synthesize_speech(self, model: str, text: str) -> AdapterResult:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds()) as client:
                resp = await client.post(
                    f"{self.base_url}/{model}",
                    headers={**self._headers(), "Content-Type": "application/json"},
                    json={"inputs": text},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("Hugging Face TTS timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        return AdapterResult(
            output_text=f"Synthesised speech via Hugging Face ({model}).",
            media_bytes=resp.content,
            media_mime=resp.headers.get("content-type", "audio/flac"),
            usage_units=round(len(text) / 1000.0, 3),
            unit_type="1k_chars",
        )

    async def generate_image(self, model: str, prompt: str) -> AdapterResult:
        try:
            async with httpx.AsyncClient(timeout=max(self.timeout_seconds(), 90.0)) as client:
                resp = await client.post(
                    f"{self.base_url}/{model}",
                    headers={**self._headers(), "Content-Type": "application/json"},
                    json={"inputs": prompt},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("Hugging Face image gen timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        return AdapterResult(
            output_text=f"Generated image via Hugging Face ({model}).",
            media_bytes=resp.content,
            media_mime=resp.headers.get("content-type", "image/png"),
            usage_units=1.0,
            unit_type="images",
        )

    async def generate_video(self, model: str, prompt: str) -> AdapterResult:
        try:
            async with httpx.AsyncClient(timeout=max(self.timeout_seconds(), 120.0)) as client:
                resp = await client.post(
                    f"{self.base_url}/{model}",
                    headers={**self._headers(), "Content-Type": "application/json"},
                    json={"inputs": prompt},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("Hugging Face video gen timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        return AdapterResult(
            output_text=f"Generated video via Hugging Face ({model}).",
            media_bytes=resp.content,
            media_mime=resp.headers.get("content-type", "video/mp4"),
            usage_units=1.0,
            unit_type="videos",
        )
