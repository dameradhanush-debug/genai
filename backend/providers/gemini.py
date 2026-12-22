from __future__ import annotations

import asyncio
import base64
from typing import AsyncIterator, Optional

from google import genai

from providers.base import AdapterResult, BaseProviderAdapter, ProviderError
from schemas import ModelInfo


class GeminiAdapter(BaseProviderAdapter):
    """Google Gemini adapter using the current google-genai >= 3.8.0 Interactions API.
    Supports Text, Streaming, STT, TTS, Vision, Image Generation, Native Video Understanding & Video Generation.
    """

    def _client(self, api_version: str = "v1") -> genai.Client:
        key = self.require_key()
        return genai.Client(
            api_key=key,
            http_options={"api_version": api_version},
        )

    def _handle_sdk_error(self, exc: Exception) -> ProviderError:
        msg = str(exc)
        low = msg.lower()
        if "429" in msg or "quota" in low or "rate" in low:
            return ProviderError(f"Google Gemini rate limit: {msg[:200]}", kind="rate_limit", status_code=429)
        if "401" in msg or "403" in msg or "api key" in low:
            return ProviderError(f"Google Gemini auth error: {msg[:200]}", kind="missing_key", status_code=401)
        if "timeout" in low:
            return ProviderError(f"Google Gemini timed out: {msg[:200]}", kind="timeout")
        return ProviderError(f"Google Gemini error: {msg[:240]}", kind="provider_error")

    async def _fetch_models_from_api(self) -> list[ModelInfo]:
        def _list() -> list[ModelInfo]:
            client = self._client("v1")
            out: list[ModelInfo] = []
            for m in client.models.list():
                mid = (m.name or "").replace("models/", "")
                if not mid:
                    continue
                if any(
                    skip in mid
                    for skip in (
                        "gemini-1.",
                        "gemini-2.0",
                        "gemini-2.5",
                        "embedding",
                        "antigravity-",
                        "deep-research",
                        "lyria-",
                        "gemini-4-argon",
                        "gemini-helium",
                        "gemini-4-helium",
                    )
                ):
                    continue
                out.append(
                    ModelInfo(
                        id=mid,
                        provider_id=self.id,
                        name=getattr(m, "display_name", None) or mid,
                        tasks=self._infer_tasks_for_model(mid),
                        source="api",
                    )
                )
            return out[:40]

        return await asyncio.to_thread(_list)

    async def generate_text(
        self, model: str, prompt: str, system_prompt: Optional[str] = None
    ) -> AdapterResult:
        def _call():
            client = self._client("v1")
            kwargs: dict = {
                "model": model,
                "input": prompt,
                "store": False,
                "timeout": self.timeout_seconds(),
            }
            if system_prompt:
                kwargs["system_instruction"] = system_prompt
            return client.interactions.create(**kwargs)

        try:
            interaction = await asyncio.to_thread(_call)
        except Exception as exc:
            raise self._handle_sdk_error(exc) from exc

        text = (interaction.output_text or "").strip()
        usage = getattr(interaction, "usage", None)
        in_tok = int(getattr(usage, "total_input_tokens", 0) or getattr(usage, "input_tokens", 0) or 0)
        out_tok = int(getattr(usage, "total_output_tokens", 0) or getattr(usage, "output_tokens", 0) or 0)
        total = int(getattr(usage, "total_tokens", 0) or (in_tok + out_tok))
        return AdapterResult(
            output_text=text,
            input_tokens=in_tok,
            output_tokens=out_tok,
            usage_units=float(total),
            unit_type="tokens",
        )

    async def stream_text(
        self, model: str, prompt: str, system_prompt: Optional[str] = None
    ) -> AsyncIterator[str]:
        def _collect_stream() -> list[str]:
            client = self._client("v1")
            kwargs: dict = {"model": model, "input": prompt, "stream": True, "store": False}
            if system_prompt:
                kwargs["system_instruction"] = system_prompt
            chunks: list[str] = []
            for event in client.interactions.create(**kwargs):
                if getattr(event, "event_type", "") == "step.delta":
                    delta = getattr(event, "delta", None)
                    if delta and getattr(delta, "type", "") == "text" and getattr(delta, "text", None):
                        chunks.append(delta.text)
            return chunks

        try:
            chunks = await asyncio.to_thread(_collect_stream)
        except Exception as exc:
            raise self._handle_sdk_error(exc) from exc
        for c in chunks:
            yield c

    async def transcribe_audio(
        self,
        model: str,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        mime_type: str = "audio/wav",
    ) -> AdapterResult:
        def _call():
            client = self._client("v1beta")
            b64 = base64.b64encode(audio_bytes).decode("utf-8")
            return client.interactions.create(
                model=model or "gemini-transcribe-1",
                input=[{"type": "audio", "data": b64, "mime_type": mime_type or "audio/wav"}],
                store=False,
            )

        try:
            interaction = await asyncio.to_thread(_call)
        except Exception as exc:
            raise self._handle_sdk_error(exc) from exc
        return AdapterResult(
            output_text=(interaction.output_text or "").strip(),
            usage_units=0.5,
            unit_type="minutes",
        )

    async def synthesize_speech(self, model: str, text: str) -> AdapterResult:
        def _call():
            client = self._client("v1")
            return client.interactions.create(
                model=model or "gemini-3.8-flash-lite-tts",
                input=text,
                response_modalities=["audio"],
                store=False,
            )

        try:
            interaction = await asyncio.to_thread(_call)
        except Exception as exc:
            raise self._handle_sdk_error(exc) from exc

        audio = getattr(interaction, "output_audio", None)
        if not audio or not getattr(audio, "data", None):
            raise ProviderError("Gemini TTS did not return audio data.", kind="provider_error")
        return AdapterResult(
            output_text=f"Synthesised speech via Google Gemini ({model}).",
            media_bytes=base64.b64decode(audio.data),
            media_mime=getattr(audio, "mime_type", None) or "audio/wav",
            usage_units=round(len(text) / 1000.0, 3),
            unit_type="1k_chars",
        )

    async def analyze_image(
        self, model: str, image_bytes: bytes, mime_type: str, prompt: str
    ) -> AdapterResult:
        def _call():
            client = self._client("v1")
            b64 = base64.b64encode(image_bytes).decode("utf-8")
            return client.interactions.create(
                model=model or "gemini-4-hydrogen",
                input=[
                    {"type": "image", "data": b64, "mime_type": mime_type or "image/png"},
                    {"type": "text", "text": prompt or "Describe this image in detail."},
                ],
                store=False,
            )

        try:
            interaction = await asyncio.to_thread(_call)
        except Exception as exc:
            raise self._handle_sdk_error(exc) from exc

        usage = getattr(interaction, "usage", None)
        in_tok = int(getattr(usage, "total_input_tokens", 0) or 0)
        out_tok = int(getattr(usage, "total_output_tokens", 0) or 0)
        return AdapterResult(
            output_text=(interaction.output_text or "").strip(),
            input_tokens=in_tok,
            output_tokens=out_tok,
            usage_units=float(in_tok + out_tok),
            unit_type="tokens",
        )

    async def generate_image(self, model: str, prompt: str) -> AdapterResult:
        def _call():
            client = self._client("v1")
            return client.interactions.create(
                model=model or "gemini-nano-banana-2.1",
                input=prompt,
                response_modalities=["text", "image"],
                store=False,
            )

        try:
            interaction = await asyncio.to_thread(_call)
        except Exception as exc:
            raise self._handle_sdk_error(exc) from exc

        img = getattr(interaction, "output_image", None)
        if not img or not getattr(img, "data", None):
            raise ProviderError("Gemini image model did not return image bytes.", kind="provider_error")
        return AdapterResult(
            output_text=(interaction.output_text or f"Generated image with Google Gemini ({model}).").strip(),
            media_bytes=base64.b64decode(img.data),
            media_mime=getattr(img, "mime_type", None) or "image/png",
            usage_units=1.0,
            unit_type="images",
        )

    async def generate_video(self, model: str, prompt: str) -> AdapterResult:
        def _call():
            client = self._client("v1")
            return client.interactions.create(
                model=model or "gemini-omni-1.2-flash",
                input=prompt,
                response_modalities=["video"],
                store=False,
            )

        try:
            interaction = await asyncio.to_thread(_call)
        except Exception as exc:
            raise self._handle_sdk_error(exc) from exc

        # Extract video content from steps if present
        video_bytes = None
        video_mime = "video/mp4"
        for step in getattr(interaction, "steps", []) or []:
            for item in getattr(step, "content", []) or []:
                if getattr(item, "type", "") == "video" and getattr(item, "data", None):
                    video_bytes = base64.b64decode(item.data)
                    video_mime = getattr(item, "mime_type", None) or "video/mp4"
                    break
        if not video_bytes:
            raise ProviderError("Gemini video generation did not return video bytes.", kind="provider_error")
        return AdapterResult(
            output_text=f"Generated video clip via Google Gemini ({model}).",
            media_bytes=video_bytes,
            media_mime=video_mime,
            usage_units=1.0,
            unit_type="videos",
        )

    async def summarize_video(
        self,
        model: str,
        video_bytes: bytes,
        mime_type: str,
        prompt: str,
        frames_b64: Optional[list[str]] = None,
        transcript: Optional[str] = None,
    ) -> AdapterResult:
        """Native video understanding via Google Gemini Interactions API."""

        def _call():
            client = self._client("v1")
            b64 = base64.b64encode(video_bytes).decode("utf-8")
            return client.interactions.create(
                model=model or "gemini-4-hydrogen",
                input=[
                    {"type": "video", "data": b64, "mime_type": mime_type or "video/mp4"},
                    {"type": "text", "text": prompt or "Summarise this video clip clearly."},
                ],
                store=False,
            )

        try:
            interaction = await asyncio.to_thread(_call)
        except Exception as exc:
            raise self._handle_sdk_error(exc) from exc

        usage = getattr(interaction, "usage", None)
        in_tok = int(getattr(usage, "total_input_tokens", 0) or 0)
        out_tok = int(getattr(usage, "total_output_tokens", 0) or 0)
        return AdapterResult(
            output_text=(interaction.output_text or "").strip(),
            input_tokens=in_tok,
            output_tokens=out_tok,
            usage_units=float(in_tok + out_tok),
            unit_type="tokens",
        )
