# PolyGen: One Portal, Every Model

**PolyGen** is a unified multimodal GenAI web portal built for the 8-hour GenAI hackathon. It connects **12 AI providers** across **4 modalities (Text, Audio, Image, Video)** through a single clean adapter interface, complete with **3+ model side-by-side Compare Mode**, **strict ±10% one-click Summarisation (25–500 words)**, **real-time latency/token/cost metrics**, **visible failure fallbacks**, **SQLite prompt history**, and **all 3 bonus features** (Auto Cost/Speed Router, SSE Streaming, and a 4-stage Chained Multimodal Workflow).

---

## Quick Start

### 1. Configure API Keys (Server-Side Only)
Copy `.env.example` to `.env` in the project root and add any API keys you have:

```bash
cp .env.example .env
```

> **Security**: API keys are loaded exclusively by the FastAPI backend via `python-dotenv` and are never exposed to the browser or committed to git (`.env` is gitignored). Any provider without a key cleanly displays as **`Not configured`** and activates a visible fallback without breaking the portal.

### 2. Run the Backend (FastAPI)

```bash
cd backend
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/uvicorn main:app --reload --port 8000
```

### 3. Run the Frontend (React + Vite + Tailwind)

```bash
cd frontend
npm install
npm run dev
```

Open **http://127.0.0.1:5173** in your browser.

---

## Architecture & How Routing Works

1. **One-File Adapter Pattern (`backend/providers/`)**:
   - Every provider subclasses `BaseProviderAdapter` (or `OpenAICompatibleAdapter` for OpenAI-schema APIs) in `backend/providers/<id>.py`.
   - Adding a 13th provider requires **only 1 adapter file + 1 YAML entry** in `backend/config/providers.yaml`.
   - `ProviderRegistry` dynamically imports adapters from `providers.yaml` at startup.
2. **Dynamic Model Discovery**:
   - Configured providers query their live `/models` API (cached for 5 minutes) and merge results with task-capability and unit-pricing metadata so the UI only offers models that support the chosen modality/task.
3. **Auto-Routing & Visible Fallback (`backend/services/router.py`)**:
   - **`Auto Router — Fastest`** picks the configured provider/model with the highest `speed_score` for the active task.
   - **`Auto Router — Cheapest`** picks the configured provider/model with the lowest estimated unit/token cost.
   - On missing API keys, HTTP `429` rate limits, or timeouts, PolyGen automatically routes to the configured fallback (`POLYGEN_FALLBACK_PROVIDER`, defaulting to Groq) or to a transparent local demo fallback if zero keys are configured, displaying an amber **Visible Fallback** banner explaining why.
4. **Strict ±10% Word-Limit Summariser (`backend/services/summariser.py`)**:
   - Attached to **every input and output** across Studio and Compare Mode (25–500 words, default 100).
   - Uses a 2-pass LLM refinement loop + deterministic boundary guard to guarantee the returned summary falls within ±10% of the chosen limit and displays its exact word count.
5. **Dual Video Summarisation (`backend/services/media_utils.py`)**:
   - Native video upload for **Google Gemini** (`google-genai` Interactions API).
   - Universal `ffmpeg` keyframe + Whisper audio-transcript extraction pipeline for vision-capable providers (Groq, OpenAI, Anthropic).

---

## Provider–Modality Support Table (All 12 Providers)

| Group | Provider | Env Var | Dynamic `/models` | Text (Chat/QA/Trans/Code) | Audio (STT / TTS) | Image (Vision / Gen) | Video (Gen / Summarise) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Free tier** | **Groq** | `GROQ_API_KEY` | Yes | Yes | STT | Vision | Summarise (`ffmpeg`+Whisper) |
| **Proprietary** | **OpenAI** | `OPENAI_API_KEY` | Yes | Yes | STT & TTS | Vision & Gen | Summarise (`ffmpeg`+Whisper) |
| **Proprietary** | **Anthropic** | `ANTHROPIC_API_KEY` | Yes | Yes | — | Vision | Summarise (`ffmpeg`+Vision) |
| **Proprietary** | **Google Gemini** | `GEMINI_API_KEY` | Yes | Yes | STT & TTS | Vision & Gen | Gen (`gemini-omni-1.2-flash`) & Native Summarise |
| **Proprietary** | **xAI** | `XAI_API_KEY` | Yes | Yes | — | Vision & Gen | — |
| **Proprietary** | **Mistral** | `MISTRAL_API_KEY` | Yes | Yes | — | Vision | — |
| **Proprietary** | **Cohere** | `COHERE_API_KEY` | Yes | Yes | — | — | — |
| **Proprietary** | **DeepSeek** | `DEEPSEEK_API_KEY` | Yes | Yes | — | — | — |
| **Aggregator** | **OpenRouter** | `OPENROUTER_API_KEY` | Yes | Yes | — | Vision | — |
| **Media / Agg** | **Hugging Face** | `HUGGINGFACE_API_KEY` | Yes | Yes | STT & TTS | Gen | Gen |
| **Media** | **ElevenLabs** | `ELEVENLABS_API_KEY` | Yes | — | STT & TTS | — | — |
| **Media** | **Runway** | `RUNWAY_API_KEY` | Config | — | — | Gen | Gen |

---

## 5-Minute Live Demo Script

1. **0:00–0:45 — Portal Overview & 12 Providers**: Point out the left sidebar showing all 12 providers (`Configured` vs `Not configured`) and show `backend/config/providers.yaml` to demonstrate the 1-file + 1-config-entry adapter architecture.
2. **0:45–1:45 — Text + Streaming + Strict ±10% Summariser**: Run a Chat/Code prompt with SSE streaming enabled, then adjust the **Summarise Output** slider (e.g., 60 words) to show the verified word count within ±10%.
3. **1:45–2:45 — Compare Mode (3+ Models) & Metrics**: Switch to **Compare (3+)**, broadcast one prompt to Groq, Gemini, and OpenAI simultaneously, and highlight the **Fastest** / **Cheapest** winner badges, latency, tokens, and estimated cost.
4. **2:45–3:45 — Audio, Image & Video Modalities**: Run Text-to-Speech (play audio), Image Generation (view PNG), and Video Generation/Summarisation (play clip / upload video).
5. **3:45–4:30 — Reliability & Visible Fallback**: Toggle **Test Fallback → Simulate 429 Rate Limit** in Studio to demonstrate automatic fallback routing with the amber explanation banner.
6. **4:30–5:00 — Bonus Chained Pipeline & History**: Trigger **Chain Pipeline** (`Speech/Script → ±10% Summary → Image → Video`) and open **History** to show the persistent SQLite audit log.
