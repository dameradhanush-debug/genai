from __future__ import annotations

import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

# Load .env from project root (keys stay server-side only)
ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

from providers import ProviderRegistry
from schemas import (
    ChainRequest,
    ChainResponse,
    ChainStepResult,
    CompareRequest,
    CompareResponse,
    ExecutionRequest,
    ExecutionResponse,
    HistoryItem,
    ModelInfo,
    ProviderInfo,
    SummariseRequest,
    SummariseResponse,
)
from services.history import HistoryStore
from services.media_utils import MEDIA_DIR
from services.router import PolyGenRouter
from services.summariser import summarise_to_word_limit


registry = ProviderRegistry()
router = PolyGenRouter(registry)
history_store = HistoryStore()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await history_store.init()
    yield


app = FastAPI(title="PolyGen — One Portal, Every Model", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")


@app.get("/api/health")
async def health():
    configured = sum(1 for p in registry.all() if p.is_configured())
    return {
        "status": "ok",
        "providers_total": len(registry.all()),
        "providers_configured": configured,
    }


@app.get("/api/providers", response_model=list[ProviderInfo])
async def list_providers():
    return [
        ProviderInfo(
            id=p.id,
            name=p.name,
            group=p.group,
            configured=p.is_configured(),
            status="Configured" if p.is_configured() else "Not configured",
            env_key=p.env_key,
            tasks=p.tasks,
            dynamic_models=p.dynamic_models,
        )
        for p in registry.all()
    ]


@app.get("/api/models", response_model=list[ModelInfo])
async def list_models(
    provider: Optional[str] = Query(default=None),
    task: Optional[str] = Query(default=None),
):
    if provider and provider not in ("auto:cheapest", "auto:fastest"):
        adapter = registry.get(provider)
        if not adapter:
            return []
        return await adapter.list_models(task=task)

    all_models: list[ModelInfo] = []
    for adapter in registry.all():
        if task and task not in adapter.tasks:
            continue
        all_models.extend(await adapter.list_models(task=task))
    return all_models


@app.post("/api/execute", response_model=ExecutionResponse)
async def execute_task(req: ExecutionRequest):
    if req.modality == "text" and req.task == "summarise":
        # Enforce strict ±10% word limit even when triggered via main execute
        sum_res = await summarise_to_word_limit(
            router=router,
            text=req.prompt,
            word_limit=req.word_limit,
            provider=req.provider,
            model=req.model,
        )
        from datetime import datetime, timezone

        res = ExecutionResponse(
            id=uuid.uuid4().hex[:12],
            modality="text",
            task="summarise",
            requested_provider=req.provider,
            requested_model=req.model or "auto",
            provider_used=sum_res.provider_used,
            model_used=sum_res.model_used,
            output_text=sum_res.summary,
            word_count=sum_res.word_count,
            metrics=sum_res.metrics,
            fallback_triggered=sum_res.fallback_triggered,
            fallback_reason=sum_res.fallback_reason,
            routing_note=f"Strict ±10% Summariser ({sum_res.passes_used} pass, target {req.word_limit}w)",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
    else:
        res = await router.execute(req)

    await history_store.add(
        item_id=res.id,
        created_at=res.created_at,
        mode="single",
        modality=res.modality,
        task=res.task,
        prompt=req.prompt[:500] or f"[{req.task} media input]",
        provider_used=res.provider_used,
        model_used=res.model_used,
        output_text=res.output_text,
        media_url=res.media_url,
        word_count=res.word_count,
        latency_ms=res.metrics.latency_ms,
        usage_units=res.metrics.usage_units,
        unit_type=res.metrics.unit_type,
        estimated_cost_usd=res.metrics.estimated_cost_usd,
        fallback_triggered=res.fallback_triggered,
        fallback_reason=res.fallback_reason,
    )
    return res


@app.post("/api/stream")
async def stream_task(req: ExecutionRequest):
    async def event_gen():
        async for evt in router.stream_text(req):
            yield f"data: {json.dumps(evt)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.post("/api/compare", response_model=CompareResponse)
async def compare_models(req: CompareRequest):
    compare_id = uuid.uuid4().hex[:10]

    async def _run_one(target):
        sub_req = ExecutionRequest(
            modality=req.modality,
            task=req.task,
            provider=target.provider,
            model=target.model,
            prompt=req.prompt,
            system_prompt=req.system_prompt,
            target_language=req.target_language,
            word_limit=req.word_limit,
            media_b64=req.media_b64,
            media_mime=req.media_mime,
            media_filename=req.media_filename,
        )
        return await router.execute(sub_req)

    results: list[ExecutionResponse] = await asyncio.gather(*[_run_one(t) for t in req.targets])

    fastest_idx = min(range(len(results)), key=lambda i: results[i].metrics.latency_ms) if results else None
    cheapest_idx = min(range(len(results)), key=lambda i: results[i].metrics.estimated_cost_usd) if results else None

    for r in results:
        await history_store.add(
            item_id=r.id,
            created_at=r.created_at,
            mode=f"compare:{compare_id}",
            modality=r.modality,
            task=r.task,
            prompt=req.prompt[:500] or f"[{req.task} compare]",
            provider_used=r.provider_used,
            model_used=r.model_used,
            output_text=r.output_text,
            media_url=r.media_url,
            word_count=r.word_count,
            latency_ms=r.metrics.latency_ms,
            usage_units=r.metrics.usage_units,
            unit_type=r.metrics.unit_type,
            estimated_cost_usd=r.metrics.estimated_cost_usd,
            fallback_triggered=r.fallback_triggered,
            fallback_reason=r.fallback_reason,
        )

    return CompareResponse(
        compare_id=compare_id,
        results=results,
        fastest_index=fastest_idx,
        cheapest_index=cheapest_idx,
    )


@app.post("/api/summarise", response_model=SummariseResponse)
async def summarise_endpoint(req: SummariseRequest):
    return await summarise_to_word_limit(
        router=router,
        text=req.text,
        word_limit=req.word_limit,
        provider=req.provider,
        model=req.model,
    )


@app.post("/api/chain", response_model=ChainResponse)
async def run_chained_workflow(req: ChainRequest):
    """Bonus workflow: Speech (STT) -> ±10% Summary -> Image Generation -> Video Generation."""
    chain_id = uuid.uuid4().hex[:10]
    steps: list[ChainStepResult] = []

    # Step 1: Speech-to-Text (or text fallback if user typed a script instead of uploading audio)
    if req.audio_b64:
        s1 = await router.execute(
            ExecutionRequest(
                modality="audio",
                task="stt",
                provider=req.stt_provider,
                media_b64=req.audio_b64,
                media_mime=req.audio_mime or "audio/wav",
            )
        )
        transcript = s1.output_text
        steps.append(
            ChainStepResult(
                step="1. Speech → Text (STT)",
                provider_used=s1.provider_used,
                model_used=s1.model_used,
                output_text=transcript,
                word_count=s1.word_count,
                metrics=s1.metrics,
                fallback_triggered=s1.fallback_triggered,
                fallback_reason=s1.fallback_reason,
            )
        )
    else:
        transcript = req.text_fallback or "A futuristic solar-powered city floating above emerald ocean waves at sunrise."
        steps.append(
            ChainStepResult(
                step="1. Input Script",
                provider_used="user-input",
                model_used="direct",
                output_text=transcript,
                word_count=len(transcript.split()),
                metrics={"latency_ms": 1, "usage_units": 0, "unit_type": "tokens", "estimated_cost_usd": 0.0},
            )
        )

    # Step 2: Strict ±10% Summary
    s2 = await summarise_to_word_limit(
        router=router,
        text=transcript,
        word_limit=req.word_limit,
        provider=req.summary_provider,
    )
    steps.append(
        ChainStepResult(
            step=f"2. Summarise ({req.word_limit}w ±10%)",
            provider_used=s2.provider_used,
            model_used=s2.model_used,
            output_text=s2.summary,
            word_count=s2.word_count,
            metrics=s2.metrics,
            fallback_triggered=s2.fallback_triggered,
            fallback_reason=s2.fallback_reason,
        )
    )

    # Step 3: Image Generation from Summary
    s3 = await router.execute(
        ExecutionRequest(
            modality="image",
            task="image_generation",
            provider=req.image_provider,
            prompt=f"Cinematic concept art illustrating: {s2.summary}",
        )
    )
    steps.append(
        ChainStepResult(
            step="3. Summary → Image",
            provider_used=s3.provider_used,
            model_used=s3.model_used,
            output_text=s3.output_text,
            media_url=s3.media_url,
            media_mime=s3.media_mime,
            word_count=s3.word_count,
            metrics=s3.metrics,
            fallback_triggered=s3.fallback_triggered,
            fallback_reason=s3.fallback_reason,
        )
    )

    # Step 4: Video Generation from Summary
    s4 = await router.execute(
        ExecutionRequest(
            modality="video",
            task="video_generation",
            provider=req.video_provider,
            prompt=f"Smooth cinematic camera sweep of: {s2.summary}",
        )
    )
    steps.append(
        ChainStepResult(
            step="4. Image/Prompt → Video",
            provider_used=s4.provider_used,
            model_used=s4.model_used,
            output_text=s4.output_text,
            media_url=s4.media_url,
            media_mime=s4.media_mime,
            word_count=s4.word_count,
            metrics=s4.metrics,
            fallback_triggered=s4.fallback_triggered,
            fallback_reason=s4.fallback_reason,
        )
    )

    total_latency = sum(st.metrics.latency_ms for st in steps)
    total_cost = round(sum(st.metrics.estimated_cost_usd for st in steps), 6)

    return ChainResponse(
        chain_id=chain_id,
        steps=steps,
        total_latency_ms=total_latency,
        total_cost_usd=total_cost,
    )


@app.get("/api/history", response_model=list[HistoryItem])
async def get_history(limit: int = Query(default=50, ge=1, le=200)):
    return await history_store.list_recent(limit=limit)


@app.delete("/api/history")
async def clear_history():
    await history_store.clear()
    return {"cleared": True}
