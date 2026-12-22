from __future__ import annotations

import base64
import io
import math
import struct
import subprocess
import tempfile
import uuid
import wave
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw


MEDIA_DIR = Path(__file__).resolve().parent.parent / "data" / "media"
MEDIA_DIR.mkdir(parents=True, exist_ok=True)


def save_media_bytes(data: bytes, mime_type: str, prefix: str = "out") -> tuple[str, str]:
    ext_map = {
        "image/png": "png",
        "image/jpeg": "jpg",
        "image/webp": "webp",
        "audio/mpeg": "mp3",
        "audio/mp3": "mp3",
        "audio/wav": "wav",
        "audio/webm": "webm",
        "video/mp4": "mp4",
        "video/webm": "webm",
    }
    ext = ext_map.get((mime_type or "").split(";")[0].strip().lower(), "bin")
    filename = f"{prefix}_{uuid.uuid4().hex[:12]}.{ext}"
    out_path = MEDIA_DIR / filename
    out_path.write_bytes(data)
    return f"/media/{filename}", mime_type


def extract_video_frames_and_audio(
    video_bytes: bytes, max_frames: int = 4
) -> tuple[list[str], Optional[bytes]]:
    """Use ffmpeg to sample JPEG keyframes and extract mono 16kHz WAV audio from an uploaded video."""
    frames_b64: list[str] = []
    audio_bytes: Optional[bytes] = None

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        in_video = tmp / "input.mp4"
        in_video.write_bytes(video_bytes)

        # Sample keyframes
        frame_pattern = str(tmp / "frame_%02d.jpg")
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(in_video),
                    "-vf",
                    "fps=1,scale=640:-1",
                    "-vframes",
                    str(max_frames),
                    frame_pattern,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=20,
                check=False,
            )
            for fp in sorted(tmp.glob("frame_*.jpg"))[:max_frames]:
                frames_b64.append(base64.b64encode(fp.read_bytes()).decode("utf-8"))
        except Exception:
            pass

        # Extract audio track if present
        out_wav = tmp / "audio.wav"
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(in_video),
                    "-vn",
                    "-acodec",
                    "pcm_s16le",
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    str(out_wav),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=20,
                check=False,
            )
            if out_wav.exists() and out_wav.stat().st_size > 100:
                audio_bytes = out_wav.read_bytes()
        except Exception:
            pass

    return frames_b64, audio_bytes


def generate_demo_wav(text: str) -> bytes:
    """Generate a clean pleasant 1.5s tone WAV when zero TTS providers are configured."""
    sample_rate = 16000
    duration = 1.5
    n_samples = int(sample_rate * duration)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        freqs = [440.0, 554.37, 659.25]
        frames = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            freq = freqs[min(len(freqs) - 1, int(t / 0.5))]
            env = min(1.0, i / 800.0) * min(1.0, (n_samples - i) / 1600.0)
            val = int(12000 * env * math.sin(2.0 * math.pi * freq * t))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def generate_demo_image(prompt: str) -> bytes:
    """Generate a styled PNG preview card when zero image-gen providers are configured."""
    w, h = 768, 512
    img = Image.new("RGB", (w, h), (15, 23, 42))
    draw = ImageDraw.Draw(img)
    for y in range(h):
        r = int(20 + (y / h) * 45)
        g = int(25 + (y / h) * 35)
        b = int(60 + (y / h) * 90)
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    draw.rectangle([(32, 32), (w - 32, h - 32)], outline=(129, 140, 248), width=3)
    draw.text((56, 64), "PolyGen Offline Fallback Preview", fill=(199, 210, 254))
    draw.text((56, 110), "Add an API key in .env for live image generation", fill=(148, 163, 184))
    wrapped = (prompt or "Visual preview")[:180]
    y_pos = 180
    for i in range(0, len(wrapped), 48):
        draw.text((56, y_pos), wrapped[i : i + 48], fill=(248, 250, 252))
        y_pos += 26
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def generate_demo_video(prompt: str) -> bytes:
    """Generate a 2.5s MP4 preview clip via ffmpeg when zero video-gen providers are configured."""
    png_bytes = generate_demo_image(f"Video Prompt: {prompt}")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        img_path = tmp / "frame.png"
        mp4_path = tmp / "clip.mp4"
        img_path.write_bytes(png_bytes)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loop",
                "1",
                "-i",
                str(img_path),
                "-t",
                "2.5",
                "-vf",
                "scale=640:426,format=yuv420p",
                "-c:v",
                "libx264",
                "-movflags",
                "+faststart",
                str(mp4_path),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
            check=False,
        )
        if mp4_path.exists():
            return mp4_path.read_bytes()
    return b""
