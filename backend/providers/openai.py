from __future__ import annotations

import base64

import httpx

from providers.base import AdapterResult, OpenAICompatibleAdapter, ProviderError


class OpenAIAdapter(OpenAICompatibleAdapter):
    """OpenAI adapter (Text, Vision, Whisper STT, TTS, Image Generation)."""

    async def transcribe_audio(
        self,
        model: str,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        mime_type: str = "audio/wav",
    ) -> AdapterResult:
        headers = {"Authorization": f"Bearer {self.require_key()}"}
        files = {"file": (filename, audio_bytes, mime_type)}
        data = {"model": model}
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds()) as client:
                resp = await client.post(
                    f"{self.base_url}/audio/transcriptions",
                    headers=headers,
                    files=files,
                    data=data,
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("OpenAI STT timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        text = resp.json().get("text", "").strip()
        return AdapterResult(output_text=text, usage_units=0.5, unit_type="minutes")

    async def synthesize_speech(self, model: str, text: str) -> AdapterResult:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds()) as client:
                resp = await client.post(
                    f"{self.base_url}/audio/speech",
                    headers=self._headers(),
                    json={"model": model, "input": text, "voice": "alloy", "response_format": "mp3"},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("OpenAI TTS timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        return AdapterResult(
            output_text=f"Synthesised speech ({len(text)} chars) via {model}.",
            media_bytes=resp.content,
            media_mime="audio/mpeg",
            usage_units=round(len(text) / 1000.0, 3),
            unit_type="1k_chars",
        )

    async def generate_image(self, model: str, prompt: str) -> AdapterResult:
        try:
            async with httpx.AsyncClient(timeout=max(self.timeout_seconds(), 90.0)) as client:
                resp = await client.post(
                    f"{self.base_url}/images/generations",
                    headers=self._headers(),
                    json={"model": model, "prompt": prompt, "size": "1024x1024", "n": 1},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("OpenAI image generation timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        item = resp.json()["data"][0]
        if item.get("b64_json"):
            img_bytes = base64.b64decode(item["b64_json"])
        else:
            async with httpx.AsyncClient(timeout=30.0) as client:
                dl = await client.get(item["url"])
                img_bytes = dl.content
        return AdapterResult(
            output_text=f"Generated image with OpenAI {model}.",
            media_bytes=img_bytes,
            media_mime="image/png",
            usage_units=1.0,
            unit_type="images",
        )
