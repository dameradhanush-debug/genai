from __future__ import annotations

import base64
import os
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Optional

import httpx

from schemas import ModelInfo


class ProviderError(Exception):
    def __init__(self, message: str, kind: str = "provider_error", status_code: Optional[int] = None):
        super().__init__(message)
        self.kind = kind  # missing_key | rate_limit | timeout | provider_error | unsupported
        self.status_code = status_code


@dataclass
class AdapterResult:
    output_text: str = ""
    media_bytes: Optional[bytes] = None
    media_mime: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    usage_units: float = 0.0
    unit_type: str = "tokens"
    raw_meta: dict[str, Any] = field(default_factory=dict)


class BaseProviderAdapter:
    """Common interface for every PolyGen provider.
    Adding a new provider requires ONLY one adapter subclass file + one YAML entry.
    """

    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.id: str = config["id"]
        self.name: str = config["name"]
        self.group: str = config["group"]
        self.env_key: str = config["env_key"]
        self.base_url: str = config.get("base_url", "").rstrip("/")
        self.tasks: list[str] = list(config.get("tasks", []))
        self.dynamic_models: bool = bool(config.get("dynamic_models", False))
        self._model_cache: Optional[tuple[float, list[ModelInfo]]] = None

    @property
    def api_key(self) -> str:
        return os.getenv(self.env_key, "").strip()

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def require_key(self) -> str:
        key = self.api_key
        if not key:
            raise ProviderError(
                f"{self.name} is not configured ({self.env_key} missing).",
                kind="missing_key",
            )
        return key

    def timeout_seconds(self) -> float:
        return float(os.getenv("POLYGEN_TIMEOUT_SECONDS", "60"))

    def default_model_infos(self) -> list[ModelInfo]:
        infos: list[ModelInfo] = []
        for item in self.config.get("default_models", []):
            infos.append(
                ModelInfo(
                    id=item["id"],
                    provider_id=self.id,
                    name=item.get("name", item["id"]),
                    tasks=item.get("tasks", self.tasks),
                    source="config",
                    cost_per_1m_in=float(item.get("cost_per_1m_in", 0.0)),
                    cost_per_1m_out=float(item.get("cost_per_1m_out", 0.0)),
                    cost_per_unit=float(item.get("cost_per_unit", 0.0)),
                    unit_type=item.get("unit_type", "tokens"),
                    speed_score=int(item.get("speed_score", 80)),
                )
            )
        return infos

    def get_model_pricing(self, model_id: str) -> ModelInfo:
        for info in self.default_model_infos():
            if info.id == model_id:
                return info
        return ModelInfo(id=model_id, provider_id=self.id, name=model_id, tasks=self.tasks)

    def estimate_cost(self, model_id: str, result: AdapterResult) -> float:
        info = self.get_model_pricing(model_id)
        if result.unit_type == "tokens":
            in_cost = (result.input_tokens / 1_000_000.0) * info.cost_per_1m_in
            out_cost = (result.output_tokens / 1_000_000.0) * info.cost_per_1m_out
            if in_cost == 0 and out_cost == 0 and result.usage_units > 0 and info.cost_per_1m_in > 0:
                return round((result.usage_units / 1_000_000.0) * info.cost_per_1m_in, 6)
            return round(in_cost + out_cost, 6)
        return round(result.usage_units * info.cost_per_unit, 6)

    async def list_models(self, task: Optional[str] = None) -> list[ModelInfo]:
        now = time.time()
        if self._model_cache and (now - self._model_cache[0]) < 300:
            models = self._model_cache[1]
        else:
            models = self.default_model_infos()
            if self.dynamic_models and self.is_configured():
                try:
                    fetched = await self._fetch_models_from_api()
                    if fetched:
                        # Keep curated default models FIRST (so the UI defaults to the fastest/best verified model),
                        # tagging them as 'api' when confirmed live, then append additional API models.
                        fetched_map = {fm.id: fm for fm in fetched}
                        merged: list[ModelInfo] = []
                        seen: set[str] = set()
                        for m in models:
                            if m.id in fetched_map:
                                merged.append(m.model_copy(update={"source": "api"}))
                            else:
                                merged.append(m)
                            seen.add(m.id)
                        for fm in fetched:
                            if fm.id not in seen:
                                merged.append(fm)
                                seen.add(fm.id)
                        models = merged
                except Exception:
                    pass
            self._model_cache = (now, models)

        if task:
            return [m for m in models if task in m.tasks]
        return models

    async def _fetch_models_from_api(self) -> list[ModelInfo]:
        return []

    def _infer_tasks_for_model(self, model_id: str) -> list[str]:
        low = model_id.lower()
        if any(k in low for k in ("whisper", "transcribe", "scribe")):
            return ["stt"]
        if any(k in low for k in ("tts", "eleven_", "speech")):
            return ["tts"]
        if any(k in low for k in ("image", "flux", "dall-e", "imagen", "nano-banana", "sdxl")):
            return ["image_generation"]
        if any(k in low for k in ("video", "omni", "gen3", "gen4", "veo", "wan", "sora")):
            return ["video_generation"]
        tasks = [t for t in ("chat", "qa", "translation", "code", "summarise") if t in self.tasks]
        if any(k in low for k in ("vision", "4o", "gemini", "claude-3", "pixtral", "scout", "maverick", "vl")):
            if "image_understanding" in self.tasks:
                tasks.append("image_understanding")
            if "video_summarise" in self.tasks:
                tasks.append("video_summarise")
        return tasks or self.tasks

    def _raise_for_http_error(self, resp: httpx.Response) -> None:
        if resp.status_code == 429:
            raise ProviderError(
                f"{self.name} rate limit exceeded (HTTP 429).",
                kind="rate_limit",
                status_code=429,
            )
        if resp.status_code in (401, 403):
            raise ProviderError(
                f"{self.name} authentication failed (HTTP {resp.status_code}). Check {self.env_key}.",
                kind="missing_key",
                status_code=resp.status_code,
            )
        if resp.status_code >= 400:
            detail = resp.text[:300]
            raise ProviderError(
                f"{self.name} returned HTTP {resp.status_code}: {detail}",
                kind="provider_error",
                status_code=resp.status_code,
            )

    async def generate_text(
        self,
        model: str,
        prompt: str,
        system_prompt: Optional[str] = None,
    ) -> AdapterResult:
        raise ProviderError(f"{self.name} does not support text generation.", kind="unsupported")

    async def stream_text(
        self,
        model: str,
        prompt: str,
        system_prompt: Optional[str] = None,
    ) -> AsyncIterator[str]:
        res = await self.generate_text(model=model, prompt=prompt, system_prompt=system_prompt)
        yield res.output_text

    async def transcribe_audio(
        self,
        model: str,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        mime_type: str = "audio/wav",
    ) -> AdapterResult:
        raise ProviderError(f"{self.name} does not support speech-to-text.", kind="unsupported")

    async def synthesize_speech(
        self,
        model: str,
        text: str,
    ) -> AdapterResult:
        raise ProviderError(f"{self.name} does not support text-to-speech.", kind="unsupported")

    async def analyze_image(
        self,
        model: str,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
    ) -> AdapterResult:
        raise ProviderError(f"{self.name} does not support image understanding.", kind="unsupported")

    async def generate_image(
        self,
        model: str,
        prompt: str,
    ) -> AdapterResult:
        raise ProviderError(f"{self.name} does not support image generation.", kind="unsupported")

    async def generate_video(
        self,
        model: str,
        prompt: str,
    ) -> AdapterResult:
        raise ProviderError(f"{self.name} does not support video generation.", kind="unsupported")

    async def summarize_video(
        self,
        model: str,
        video_bytes: bytes,
        mime_type: str,
        prompt: str,
        frames_b64: Optional[list[str]] = None,
        transcript: Optional[str] = None,
    ) -> AdapterResult:
        """Default video understanding via sampled keyframes + transcript for vision-capable LLMs."""
        if "image_understanding" not in self.tasks and "chat" not in self.tasks:
            raise ProviderError(f"{self.name} does not support video summarisation.", kind="unsupported")
        context = prompt or "Summarise this video clip clearly."
        if transcript:
            context += f"\n\nAudio transcript:\n{transcript}"
        if frames_b64 and "image_understanding" in self.tasks:
            first_frame = base64.b64decode(frames_b64[0])
            return await self.analyze_image(
                model=model,
                image_bytes=first_frame,
                mime_type="image/jpeg",
                prompt=f"{context}\n\n(Note: keyframe extracted from the uploaded video clip.)",
            )
        return await self.generate_text(model=model, prompt=context)


class OpenAICompatibleAdapter(BaseProviderAdapter):
    """Shared mixin for OpenAI-schema compatible providers (Groq, OpenAI, xAI, Mistral, DeepSeek, OpenRouter)."""

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.require_key()}",
            "Content-Type": "application/json",
        }

    async def _fetch_models_from_api(self) -> list[ModelInfo]:
        headers = {"Authorization": f"Bearer {self.require_key()}"}
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{self.base_url}/models", headers=headers)
            if resp.status_code != 200:
                return []
            payload = resp.json()
        data = payload.get("data", []) if isinstance(payload, dict) else []
        results: list[ModelInfo] = []
        for item in data[:60]:
            mid = item.get("id")
            if not mid:
                continue
            results.append(
                ModelInfo(
                    id=mid,
                    provider_id=self.id,
                    name=item.get("name", mid),
                    tasks=self._infer_tasks_for_model(mid),
                    source="api",
                )
            )
        return results

    async def generate_text(
        self,
        model: str,
        prompt: str,
        system_prompt: Optional[str] = None,
    ) -> AdapterResult:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds()) as client:
                resp = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json={"model": model, "messages": messages, "temperature": 0.4},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError(f"{self.name} timed out.", kind="timeout") from exc

        self._raise_for_http_error(resp)
        data = resp.json()
        text = data["choices"][0]["message"]["content"] or ""
        usage = data.get("usage", {}) or {}
        in_tok = int(usage.get("prompt_tokens", 0))
        out_tok = int(usage.get("completion_tokens", 0))
        total_tok = int(usage.get("total_tokens", in_tok + out_tok))
        return AdapterResult(
            output_text=text.strip(),
            input_tokens=in_tok,
            output_tokens=out_tok,
            usage_units=float(total_tok),
            unit_type="tokens",
        )

    async def stream_text(
        self,
        model: str,
        prompt: str,
        system_prompt: Optional[str] = None,
    ) -> AsyncIterator[str]:
        import json as _json

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds()) as client:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json={"model": model, "messages": messages, "temperature": 0.4, "stream": True},
                ) as resp:
                    if resp.status_code >= 400:
                        await resp.aread()
                        self._raise_for_http_error(resp)
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        chunk = line[6:].strip()
                        if chunk == "[DONE]":
                            break
                        try:
                            parsed = _json.loads(chunk)
                            delta = parsed["choices"][0].get("delta", {}).get("content")
                            if delta:
                                yield delta
                        except Exception:
                            continue
        except httpx.TimeoutException as exc:
            raise ProviderError(f"{self.name} stream timed out.", kind="timeout") from exc

    async def analyze_image(
        self,
        model: str,
        image_bytes: bytes,
        mime_type: str,
        prompt: str,
    ) -> AdapterResult:
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        data_uri = f"data:{mime_type or 'image/png'};base64,{b64}"
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt or "Describe this image in detail."},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            }
        ]
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds()) as client:
                resp = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json={"model": model, "messages": messages, "max_tokens": 700},
                )
        except httpx.TimeoutException as exc:
            raise ProviderError(f"{self.name} vision request timed out.", kind="timeout") from exc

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
            usage_units=float(usage.get("total_tokens", in_tok + out_tok)),
            unit_type="tokens",
        )
