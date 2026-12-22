from __future__ import annotations

import asyncio

import httpx

from providers.base import AdapterResult, BaseProviderAdapter, ProviderError


class RunwayAdapter(BaseProviderAdapter):
    """Runway Gen-4 / Gen-3 video and image generation adapter with async polling."""

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.require_key()}",
            "X-Runway-Version": "2024-11-06",
            "Content-Type": "application/json",
        }

    async def _poll_task(self, client: httpx.AsyncClient, task_id: str) -> str:
        for _ in range(30):
            await asyncio.sleep(3)
            poll = await client.get(f"{self.base_url}/tasks/{task_id}", headers=self._headers())
            self._raise_for_http_error(poll)
            body = poll.json()
            status = body.get("status")
            if status == "SUCCEEDED" and body.get("output"):
                return body["output"][0]
            if status in ("FAILED", "CANCELLED"):
                raise ProviderError(f"Runway job {status}: {body.get('failure', '')}", kind="provider_error")
        raise ProviderError("Runway generation polling timed out.", kind="timeout")

    async def generate_video(self, model: str, prompt: str) -> AdapterResult:
        try:
            async with httpx.AsyncClient(timeout=max(self.timeout_seconds(), 120.0)) as client:
                resp = await client.post(
                    f"{self.base_url}/text_to_video",
                    headers=self._headers(),
                    json={"model": model or "gen4_turbo", "promptText": prompt, "duration": 5, "ratio": "1280:720"},
                )
                self._raise_for_http_error(resp)
                task_id = resp.json()["id"]
                out_url = await self._poll_task(client, task_id)
                vid = await client.get(out_url)
                vid_bytes = vid.content
        except httpx.TimeoutException as exc:
            raise ProviderError("Runway video generation timed out.", kind="timeout") from exc
        return AdapterResult(
            output_text=f"Generated video clip via Runway ({model}).",
            media_bytes=vid_bytes,
            media_mime="video/mp4",
            usage_units=1.0,
            unit_type="videos",
        )

    async def generate_image(self, model: str, prompt: str) -> AdapterResult:
        try:
            async with httpx.AsyncClient(timeout=max(self.timeout_seconds(), 90.0)) as client:
                resp = await client.post(
                    f"{self.base_url}/text_to_image",
                    headers=self._headers(),
                    json={"model": model or "gen4_image", "promptText": prompt, "ratio": "1024:1024"},
                )
                self._raise_for_http_error(resp)
                task_id = resp.json()["id"]
                out_url = await self._poll_task(client, task_id)
                img = await client.get(out_url)
                img_bytes = img.content
        except httpx.TimeoutException as exc:
            raise ProviderError("Runway image generation timed out.", kind="timeout") from exc
        return AdapterResult(
            output_text=f"Generated image via Runway ({model}).",
            media_bytes=img_bytes,
            media_mime="image/png",
            usage_units=1.0,
            unit_type="images",
        )
