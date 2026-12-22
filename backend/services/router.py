from __future__ import annotations

import base64
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Optional

from providers import ProviderRegistry
from providers.base import AdapterResult, BaseProviderAdapter, ProviderError
from schemas import ExecutionRequest, ExecutionResponse, MetricsInfo, ModelInfo
from services.media_utils import (
    extract_video_frames_and_audio,
    generate_demo_image,
    generate_demo_video,
    generate_demo_wav,
    save_media_bytes,
)
from services.summariser import count_words


class PolyGenRouter:
    """Handles capability routing, Auto Cost/Speed selection, and visible Fallback execution."""

    def __init__(self, registry: ProviderRegistry):
        self.registry = registry

    def _pick_auto(self, mode: str, task: str) -> tuple[Optional[BaseProviderAdapter], Optional[ModelInfo], str]:
        """Auto-router: picks cheapest or fastest configured provider/model for the requested task."""
        candidates: list[tuple[BaseProviderAdapter, ModelInfo]] = []
        for adapter in self.registry.configured_for_task(task):
            for m in adapter.default_model_infos():
                if task in m.tasks:
                    candidates.append((adapter, m))
        if not candidates:
            return None, None, f"No configured provider supports '{task}'; routing to visible fallback."

        if mode == "auto:cheapest":
            def cost_key(pair: tuple[BaseProviderAdapter, ModelInfo]) -> float:
                m = pair[1]
                if m.unit_type == "tokens":
                    return m.cost_per_1m_in + m.cost_per_1m_out
                return m.cost_per_unit
            adapter, model = min(candidates, key=cost_key)
            return adapter, model, f"Auto-Cheapest selected {adapter.name} / {model.id}"

        # auto:fastest
        adapter, model = max(candidates, key=lambda pair: pair[1].speed_score)
        return adapter, model, f"Auto-Fastest selected {adapter.name} / {model.id}"

    def _pick_fallback(self, task: str, exclude_provider: Optional[str] = None) -> tuple[Optional[BaseProviderAdapter], Optional[str]]:
        pref_provider = os.getenv("POLYGEN_FALLBACK_PROVIDER", "groq").strip().lower()
        pref_model = os.getenv("POLYGEN_FALLBACK_MODEL", "llama-3.3-70b-versatile").strip()

        ordered: list[BaseProviderAdapter] = []
        if pref_provider and pref_provider != exclude_provider:
            p = self.registry.get(pref_provider)
            if p and p.is_configured() and task in p.tasks:
                ordered.append(p)
        for p in self.registry.configured_for_task(task):
            if p.id != exclude_provider and p not in ordered:
                ordered.append(p)

        if not ordered:
            return None, None

        chosen = ordered[0]
        if chosen.id == pref_provider and any(m.id == pref_model and task in m.tasks for m in chosen.default_model_infos()):
            return chosen, pref_model
        for m in chosen.default_model_infos():
            if task in m.tasks:
                return chosen, m.id
        return chosen, chosen.default_model_infos()[0].id if chosen.default_model_infos() else "default"

    def _resolve_model(self, adapter: BaseProviderAdapter, task: str, requested_model: Optional[str]) -> str:
        if requested_model:
            return requested_model
        for m in adapter.default_model_infos():
            if task in m.tasks:
                return m.id
        defaults = adapter.default_model_infos()
        return defaults[0].id if defaults else "default"

    def _build_task_prompt(self, req: ExecutionRequest) -> tuple[str, Optional[str]]:
        sys_p = req.system_prompt
        if req.task == "translation":
            lang = req.target_language or "Spanish"
            return f"Translate the following text accurately into {lang}:\n\n{req.prompt}", sys_p or "You are an expert translator."
        if req.task == "code":
            return req.prompt, sys_p or "You are a senior software engineer. Provide clean, well-explained code."
        if req.task == "qa":
            return req.prompt, sys_p or "Answer clearly, accurately, and concisely."
        if req.task == "summarise":
            low = max(1, int(req.word_limit * 0.9))
            high = int(req.word_limit * 1.1)
            return (
                f"Summarise the following in approximately {req.word_limit} words "
                f"(strictly between {low} and {high} words):\n\n{req.prompt}",
                sys_p or "You are a concise, accurate summariser.",
            )
        return req.prompt, sys_p

    async def _run_adapter_task(
        self, adapter: BaseProviderAdapter, model: str, req: ExecutionRequest
    ) -> AdapterResult:
        if req.simulate_failure == "rate_limit":
            raise ProviderError(f"Simulated HTTP 429 rate limit on {adapter.name}.", kind="rate_limit", status_code=429)
        if req.simulate_failure == "timeout":
            raise ProviderError(f"Simulated request timeout on {adapter.name}.", kind="timeout")
        if req.simulate_failure == "missing_key":
            raise ProviderError(f"Simulated missing API key for {adapter.name}.", kind="missing_key")

        prompt, sys_prompt = self._build_task_prompt(req)

        if req.modality == "text":
            return await adapter.generate_text(model=model, prompt=prompt, system_prompt=sys_prompt)

        if req.modality == "audio":
            if req.task == "stt":
                if not req.media_b64:
                    raise ProviderError("Audio file is required for Speech-to-Text.", kind="provider_error")
                raw = base64.b64decode(req.media_b64)
                return await adapter.transcribe_audio(
                    model=model,
                    audio_bytes=raw,
                    filename=req.media_filename or "audio.wav",
                    mime_type=req.media_mime or "audio/wav",
                )
            return await adapter.synthesize_speech(model=model, text=req.prompt)

        if req.modality == "image":
            if req.task == "image_understanding":
                if not req.media_b64:
                    raise ProviderError("An image upload is required for Image Understanding.", kind="provider_error")
                raw = base64.b64decode(req.media_b64)
                return await adapter.analyze_image(
                    model=model,
                    image_bytes=raw,
                    mime_type=req.media_mime or "image/png",
                    prompt=req.prompt or "Describe this image in detail.",
                )
            return await adapter.generate_image(model=model, prompt=req.prompt)

        if req.modality == "video":
            if req.task == "video_generation":
                return await adapter.generate_video(model=model, prompt=req.prompt)
            if not req.media_b64:
                raise ProviderError("A video file is required for Video Summarisation.", kind="provider_error")
            raw = base64.b64decode(req.media_b64)
            frames_b64, audio_bytes = extract_video_frames_and_audio(raw, max_frames=4)
            transcript = None
            if audio_bytes:
                stt_adapter, stt_model = self._pick_fallback("stt")
                if stt_adapter and stt_model:
                    try:
                        stt_res = await stt_adapter.transcribe_audio(
                            model=stt_model,
                            audio_bytes=audio_bytes,
                            filename="clip_audio.wav",
                            mime_type="audio/wav",
                        )
                        transcript = stt_res.output_text
                    except Exception:
                        transcript = None
            return await adapter.summarize_video(
                model=model,
                video_bytes=raw,
                mime_type=req.media_mime or "video/mp4",
                prompt=req.prompt or "Summarise what happens in this video clip.",
                frames_b64=frames_b64,
                transcript=transcript,
            )

        raise ProviderError(f"Unsupported modality/task: {req.modality}/{req.task}", kind="unsupported")

    def _local_demo_fallback(self, req: ExecutionRequest, reason: str) -> AdapterResult:
        """Safe built-in fallback when zero API keys are configured so the UI remains 100% functional."""
        if req.modality == "audio" and req.task == "tts":
            wav = generate_demo_wav(req.prompt)
            return AdapterResult(
                output_text=f"[Offline Demo Audio Fallback] Synthesised preview tone for: \"{req.prompt[:120]}\"",
                media_bytes=wav,
                media_mime="audio/wav",
                usage_units=round(len(req.prompt) / 1000.0, 3),
                unit_type="1k_chars",
            )
        if req.modality == "audio" and req.task == "stt":
            return AdapterResult(
                output_text="[Offline Demo STT Fallback] Audio clip received. Configure GROQ_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY, or ELEVENLABS_API_KEY in .env for live transcription.",
                usage_units=0.5,
                unit_type="minutes",
            )
        if req.modality == "image" and req.task == "image_generation":
            png = generate_demo_image(req.prompt)
            return AdapterResult(
                output_text=f"Generated offline fallback preview for prompt: \"{req.prompt[:140]}\"",
                media_bytes=png,
                media_mime="image/png",
                usage_units=1.0,
                unit_type="images",
            )
        if req.modality == "image" and req.task == "image_understanding":
            return AdapterResult(
                output_text=f"[Offline Demo Vision Fallback] Image uploaded ({req.media_mime or 'image'}). Prompt: \"{req.prompt or 'Describe image'}\". Configure a vision-capable key (Gemini, OpenAI, Groq, Anthropic, Mistral, or xAI) in .env for live analysis.",
                input_tokens=120,
                output_tokens=36,
                usage_units=156,
                unit_type="tokens",
            )
        if req.modality == "video" and req.task == "video_generation":
            mp4 = generate_demo_video(req.prompt)
            return AdapterResult(
                output_text=f"Generated offline fallback video preview for prompt: \"{req.prompt[:140]}\"",
                media_bytes=mp4 if mp4 else None,
                media_mime="video/mp4" if mp4 else None,
                usage_units=1.0,
                unit_type="videos",
            )
        if req.modality == "video" and req.task == "video_summarise":
            return AdapterResult(
                output_text="[Offline Demo Video Summary Fallback] Video clip processed via ffmpeg frame/audio extractor. Configure GEMINI_API_KEY, GROQ_API_KEY, or OPENAI_API_KEY in .env for live multimodal video summarisation.",
                input_tokens=200,
                output_tokens=34,
                usage_units=234,
                unit_type="tokens",
            )
        # Text tasks
        preview = (
            f"[PolyGen Fallback Demo Response — {req.task.upper()}] "
            f"Received prompt: \"{req.prompt[:180]}\". "
            "No live provider key was available for this route, so PolyGen automatically activated its visible fallback handler without breaking the portal. "
            "Add GROQ_API_KEY (free tier) or any proprietary API key in .env to stream live model responses."
        )
        in_tok = max(12, len(req.prompt.split()) * 2)
        out_tok = len(preview.split()) * 2
        return AdapterResult(
            output_text=preview,
            input_tokens=in_tok,
            output_tokens=out_tok,
            usage_units=float(in_tok + out_tok),
            unit_type="tokens",
        )

    async def execute(self, req: ExecutionRequest) -> ExecutionResponse:
        start = time.perf_counter()
        routing_note: Optional[str] = None
        fallback_triggered = False
        fallback_reason: Optional[str] = None

        requested_provider = req.provider
        requested_model = req.model or "auto"

        adapter: Optional[BaseProviderAdapter] = None
        model_id: str = req.model or ""

        if req.provider in ("auto:cheapest", "auto:fastest"):
            adapter, picked_model, routing_note = self._pick_auto(req.provider, req.task)
            if adapter and picked_model:
                model_id = picked_model.id
        else:
            adapter = self.registry.get(req.provider)
            if adapter:
                model_id = self._resolve_model(adapter, req.task, req.model)

        provider_used = adapter.id if adapter else "local-demo"
        model_used = model_id or "polygen-fallback-demo"
        result: Optional[AdapterResult] = None

        try:
            if adapter is None:
                raise ProviderError(
                    f"Provider '{req.provider}' is not configured or unavailable for task '{req.task}'.",
                    kind="missing_key",
                )
            if req.task not in adapter.tasks:
                raise ProviderError(
                    f"{adapter.name} does not support task '{req.task}'.",
                    kind="unsupported",
                )
            result = await self._run_adapter_task(adapter, model_id, req)
            provider_used = adapter.id
            model_used = model_id
        except ProviderError as err:
            fallback_triggered = True
            fallback_reason = str(err)
            fb_adapter, fb_model = self._pick_fallback(
                req.task, exclude_provider=adapter.id if adapter else None
            )
            if fb_adapter and fb_model:
                try:
                    clean_req = req.model_copy(update={"simulate_failure": None})
                    result = await self._run_adapter_task(fb_adapter, fb_model, clean_req)
                    provider_used = fb_adapter.id
                    model_used = fb_model
                    fallback_reason = f"{err} → Fallback to {fb_adapter.name} ({fb_model})"
                except Exception as fb_err:
                    result = self._local_demo_fallback(req, f"{err}; fallback also failed: {fb_err}")
                    provider_used = "local-demo"
                    model_used = "polygen-fallback-demo"
                    fallback_reason = f"{err} → Visible local fallback ({fb_err})"
            else:
                result = self._local_demo_fallback(req, str(err))
                provider_used = "local-demo"
                model_used = "polygen-fallback-demo"
                fallback_reason = f"{err} → No configured fallback provider; using visible local fallback"
        except Exception as err:
            fallback_triggered = True
            fallback_reason = f"Unexpected error: {err} → Visible local fallback"
            result = self._local_demo_fallback(req, str(err))
            provider_used = "local-demo"
            model_used = "polygen-fallback-demo"

        assert result is not None
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))

        media_url: Optional[str] = None
        media_mime: Optional[str] = result.media_mime
        if result.media_bytes:
            media_url, media_mime = save_media_bytes(
                result.media_bytes, result.media_mime or "application/octet-stream", prefix=req.task
            )

        used_adapter = self.registry.get(provider_used)
        est_cost = used_adapter.estimate_cost(model_used, result) if used_adapter else 0.0

        return ExecutionResponse(
            id=uuid.uuid4().hex[:12],
            modality=req.modality,
            task=req.task,
            requested_provider=requested_provider,
            requested_model=requested_model,
            provider_used=provider_used,
            model_used=model_used,
            output_text=result.output_text,
            media_url=media_url,
            media_mime=media_mime,
            word_count=count_words(result.output_text),
            metrics=MetricsInfo(
                latency_ms=latency_ms,
                usage_units=result.usage_units,
                unit_type=result.unit_type,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                estimated_cost_usd=est_cost,
            ),
            fallback_triggered=fallback_triggered,
            fallback_reason=fallback_reason,
            routing_note=routing_note,
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    async def execute_text_internal(
        self,
        provider: str,
        model: Optional[str],
        prompt: str,
        system_prompt: Optional[str] = None,
    ) -> dict[str, Any]:
        req = ExecutionRequest(
            modality="text",
            task="chat",
            provider=provider,
            model=model,
            prompt=prompt,
            system_prompt=system_prompt,
        )
        res = await self.execute(req)
        return {
            "output_text": res.output_text,
            "provider_used": res.provider_used,
            "model_used": res.model_used,
            "input_tokens": res.metrics.input_tokens,
            "output_tokens": res.metrics.output_tokens,
            "estimated_cost_usd": res.metrics.estimated_cost_usd,
            "fallback_triggered": res.fallback_triggered,
            "fallback_reason": res.fallback_reason,
        }

    async def stream_text(self, req: ExecutionRequest) -> AsyncIterator[dict[str, Any]]:
        """SSE streaming for text tasks with automatic visible fallback."""
        start = time.perf_counter()
        prompt, sys_prompt = self._build_task_prompt(req)
        adapter: Optional[BaseProviderAdapter] = None
        model_id = req.model or ""
        routing_note: Optional[str] = None

        if req.provider in ("auto:cheapest", "auto:fastest"):
            adapter, picked, routing_note = self._pick_auto(req.provider, req.task)
            if adapter and picked:
                model_id = picked.id
        else:
            adapter = self.registry.get(req.provider)
            if adapter:
                model_id = self._resolve_model(adapter, req.task, req.model)

        try:
            if req.simulate_failure:
                raise ProviderError(f"Simulated {req.simulate_failure} during stream.", kind=req.simulate_failure)
            if not adapter or not adapter.is_configured():
                raise ProviderError(
                    f"{adapter.name if adapter else req.provider} is not configured.",
                    kind="missing_key",
                )
            yield {
                "type": "meta",
                "provider_used": adapter.id,
                "model_used": model_id,
                "fallback_triggered": False,
                "routing_note": routing_note,
            }
            chunks: list[str] = []
            async for delta in adapter.stream_text(model=model_id, prompt=prompt, system_prompt=sys_prompt):
                chunks.append(delta)
                yield {"type": "delta", "text": delta}
            full_text = "".join(chunks)
            latency_ms = max(1, int((time.perf_counter() - start) * 1000))
            in_tok = max(10, len(prompt.split()) * 2)
            out_tok = max(1, len(full_text.split()) * 2)
            est_cost = adapter.estimate_cost(
                model_id,
                AdapterResult(input_tokens=in_tok, output_tokens=out_tok, usage_units=in_tok + out_tok),
            )
            yield {
                "type": "done",
                "output_text": full_text,
                "word_count": count_words(full_text),
                "metrics": {
                    "latency_ms": latency_ms,
                    "usage_units": float(in_tok + out_tok),
                    "unit_type": "tokens",
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "estimated_cost_usd": est_cost,
                },
            }
        except Exception as err:
            # Seamless fallback to execute()
            res = await self.execute(req)
            yield {
                "type": "meta",
                "provider_used": res.provider_used,
                "model_used": res.model_used,
                "fallback_triggered": True,
                "fallback_reason": res.fallback_reason or str(err),
                "routing_note": res.routing_note,
            }
            for word in res.output_text.split(" "):
                yield {"type": "delta", "text": word + " "}
            yield {
                "type": "done",
                "output_text": res.output_text,
                "word_count": res.word_count,
                "metrics": res.metrics.model_dump(),
            }
