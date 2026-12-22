from __future__ import annotations

import httpx

from providers.base import AdapterResult, BaseProviderAdapter, ProviderError
from schemas import ModelInfo


DEFAULT_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"  # Rachel


class ElevenLabsAdapter(BaseProviderAdapter):
    """ElevenLabs media specialist adapter (TTS & Scribe STT)."""

    def _headers(self) -> dict[str, str]:
        return {"xi-api-key": self.require_key()}

    async def _fetch_models_from_api(self) -> list[ModelInfo]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{self.base_url}/models", headers=self._headers())
            if resp.status_code != 200:
                return []
            items = resp.json()
        out: list[ModelInfo] = []
        for m in items:
            mid = m.get("model_id")
            if not mid:
                continue
            tasks = ["tts"] if m.get("can_do_text_to_speech", True) else ["stt"]
            out.append(
                ModelInfo(
                    id=mid,
                    provider_id=self.id,
                    name=m.get("name", mid),
                    tasks=tasks,
                    source="api",
                )
            )
        return out

    async def synthesize_speech(self, model: str, text: str) -> AdapterResult:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds()) as client:
                resp = await client.post(
                    f"{self.base_url}/text-to-speech/{DEFAULT_VOICE_ID}",
                    headers={**self._headers(), "Content-Type": "application/json", "Accept": "audio/mpeg"},
                    json={"text": text, "model_id": model or "eleven_flash_v2_5"},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("ElevenLabs TTS timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        return AdapterResult(
            output_text=f"Synthesised speech ({len(text)} chars) via ElevenLabs ({model}).",
            media_bytes=resp.content,
            media_mime="audio/mpeg",
            usage_units=round(len(text) / 1000.0, 3),
            unit_type="1k_chars",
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
                    f"{self.base_url}/speech-to-text",
                    headers=self._headers(),
                    files={"file": (filename, audio_bytes, mime_type)},
                    data={"model_id": model or "scribe_v1"},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("ElevenLabs Scribe STT timed out.", kind="timeout") from exc
        self._raise_for_http_error(resp)
        return AdapterResult(
            output_text=resp.json().get("text", "").strip(),
            usage_units=0.5,
            unit_type="minutes",
        )
