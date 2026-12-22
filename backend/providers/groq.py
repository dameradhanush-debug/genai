from __future__ import annotations

import httpx

from providers.base import AdapterResult, OpenAICompatibleAdapter, ProviderError


class GroqAdapter(OpenAICompatibleAdapter):
    """Groq free-tier & ultra-fast inference adapter (Text, Vision, Whisper STT)."""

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
            raise ProviderError("Groq Whisper transcription timed out.", kind="timeout") from exc

        self._raise_for_http_error(resp)
        payload = resp.json()
        text = payload.get("text", "").strip()
        duration_min = max(0.1, round(len(audio_bytes) / (16000 * 2 * 60), 3))
        return AdapterResult(output_text=text, usage_units=duration_min, unit_type="minutes")
