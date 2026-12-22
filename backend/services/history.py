from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

import aiosqlite

from schemas import HistoryItem


DB_PATH = Path(__file__).resolve().parent.parent / "data" / "polygen.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


class HistoryStore:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path

    async def init(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS history (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    modality TEXT NOT NULL,
                    task TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    provider_used TEXT NOT NULL,
                    model_used TEXT NOT NULL,
                    output_text TEXT NOT NULL,
                    media_url TEXT,
                    word_count INTEGER NOT NULL,
                    latency_ms INTEGER NOT NULL,
                    usage_units REAL NOT NULL,
                    unit_type TEXT NOT NULL,
                    estimated_cost_usd REAL NOT NULL,
                    fallback_triggered INTEGER NOT NULL,
                    fallback_reason TEXT,
                    extra_json TEXT
                )
                """
            )
            await db.commit()

    async def add(
        self,
        *,
        item_id: str,
        created_at: str,
        mode: str,
        modality: str,
        task: str,
        prompt: str,
        provider_used: str,
        model_used: str,
        output_text: str,
        media_url: Optional[str],
        word_count: int,
        latency_ms: int,
        usage_units: float,
        unit_type: str,
        estimated_cost_usd: float,
        fallback_triggered: bool,
        fallback_reason: Optional[str],
        extra: Optional[dict[str, Any]] = None,
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT OR REPLACE INTO history (
                    id, created_at, mode, modality, task, prompt,
                    provider_used, model_used, output_text, media_url,
                    word_count, latency_ms, usage_units, unit_type,
                    estimated_cost_usd, fallback_triggered, fallback_reason, extra_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    created_at,
                    mode,
                    modality,
                    task,
                    prompt,
                    provider_used,
                    model_used,
                    output_text,
                    media_url,
                    word_count,
                    latency_ms,
                    usage_units,
                    unit_type,
                    estimated_cost_usd,
                    1 if fallback_triggered else 0,
                    fallback_reason,
                    json.dumps(extra) if extra else None,
                ),
            )
            await db.commit()

    async def list_recent(self, limit: int = 50) -> list[HistoryItem]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM history ORDER BY created_at DESC LIMIT ?", (limit,)
            )
            rows = await cursor.fetchall()

        items: list[HistoryItem] = []
        for r in rows:
            extra = json.loads(r["extra_json"]) if r["extra_json"] else None
            items.append(
                HistoryItem(
                    id=r["id"],
                    created_at=r["created_at"],
                    mode=r["mode"],
                    modality=r["modality"],
                    task=r["task"],
                    prompt=r["prompt"],
                    provider_used=r["provider_used"],
                    model_used=r["model_used"],
                    output_text=r["output_text"],
                    media_url=r["media_url"],
                    word_count=r["word_count"],
                    latency_ms=r["latency_ms"],
                    usage_units=r["usage_units"],
                    unit_type=r["unit_type"],
                    estimated_cost_usd=r["estimated_cost_usd"],
                    fallback_triggered=bool(r["fallback_triggered"]),
                    fallback_reason=r["fallback_reason"],
                    extra=extra,
                )
            )
        return items

    async def clear(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM history")
            await db.commit()
