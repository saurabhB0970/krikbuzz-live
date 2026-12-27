# Krikbuzz Live

A mobile-first, real-time cricket match centre with live WebSocket ball-by-ball replay, over predictions & leaderboard, AI-moderated fan chat, and strictly grounded match AI.

## Stack

- **Frontend (`frontend/`)**: React 18, Vite 6, TypeScript, Tailwind CSS 3, PWA (manifest + service worker), Web Speech API voice input, Browser Notification API wicket alerts.
- **Backend (`backend/`)**: Python 3.12, Django 5.1, Django REST Framework, Django Channels (Daphne ASGI), PostgreSQL (`DATABASE_URL` with SQLite WAL fallback), Redis (`REDIS_URL` with `InMemoryChannelLayer` + in-memory rate-limit fallback).

---

## Feature Status Matrix

| ID | Feature | Status | Notes |
| --- | --- | --- | --- |
| **M1** | Auth & Roles | Done | Hashed passwords (PBKDF2), SHA-256 hashed Bearer tokens, server-side `fan`/`admin` checks, idempotent `seed_krikbuzz` |
| **M2** | Live Feed & Cricket Engine | Done | Legal balls only for overs (`6 legal = 1.0`), wides/no-balls track extras separately, strike rotation, batter/bowler tallies, monotonic unique `(match, seq)` |
| **M3** | Realtime & Ball Simulator | Done | Continuous `demo` match simulator (<3s interval, loops forever), Channels + Redis fanout, in-process daemon fallback in `asgi.py` & supervised process option in `start.sh` |
| **M4** | Predictions & Scoring | Done | Predict next over bucket (`0-5`, `6-10`, `11+`), locks when over starts, 1 pick/fan/match/innings/over, `+10` exact / `+3` adjacent / `0` opposite, live leaderboard |
| **M5** | Fan Chat | Done | Realtime WebSocket broadcast, 5 msg / 10s sliding-window rate limit (HTTP 429, Redis + in-memory fallback), AI moderation (LLM + deterministic fallback, HTTP 422) |
| **M6** | Grounded Non-Blocking AI | Done | (a) Async 1-line ball commentary off the critical broadcast path; (b) Grounded DB-stats Q&A refusing unanswerable questions (`grounded: false`) |
| **M7** | Product Quality | Done | Mobile-first responsive UI, skeletons, empty states, error banners, live WS/sync indicator, ARIA roles, ArrowLeft/ArrowRight keyboard tab nav |
| **G1** | Redis Scaling | Done | `REDIS_URL` enables `RedisChannelLayer` + Redis rate limiting with graceful fallback |
| **G2** | AI Innings Summary | Done | Emits 3-highlight grounded summary whenever an innings finishes |
| **Bonus** | Notifications, PWA, Voice | Done | Wicket Browser Notification toggle, PWA manifest + offline shell SW (`sw.js`), Web Speech API mic input in Ask the Match |

---

## Seeded Test Logins (Idempotent)

Created automatically by `python manage.py seed_krikbuzz` (and on startup via `backend/start.sh`):

| Role | Email | Default Password |
| --- | --- | --- |
| **Admin** | `admin@krikbuzz.live` | `Admin@Krikbuzz2026!` |
| **Fan** | `fan@krikbuzz.live` | `Fan@Krikbuzz2026!` |

> Override these in production with `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD`, `SEED_FAN_EMAIL`, `SEED_FAN_PASSWORD`.

---

## Local Setup

### Option A: One-command Docker Compose (Postgres + Redis + Daphne + React)

```bash
docker compose up --build
```

- Frontend: http://localhost:5173
- Backend API: http://localhost:8000/api/health
- WebSocket: `ws://localhost:8000/ws?matchId=demo&since=0`

### Option B: Manual Local Dev (SQLite + InMemoryChannelLayer fallback)

1. **Backend**:
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py seed_krikbuzz
   RUN_SIMULATOR=true DJANGO_DEBUG=true daphne -b 0.0.0.0 -p 8000 krikbuzz.asgi:application
   ```

2. **Frontend** (new terminal):
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Open http://localhost:5173 — Vite proxies `/api` and `/ws` straight to Daphne on `:8000`.

### Running Automated Tests & Production Build

```bash
# Backend unit + contract + WebSocket replay tests
cd backend
.venv/bin/python manage.py test matches -v 2

# Frontend typecheck + production bundle
cd frontend
npm run build
```

---

## Environment Variables

See [`.env.example`](./.env.example) for the full list (zero real secrets).

| Variable | Required in Prod | Description |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Yes | Random secret key (auto-generated in `render.yaml`) |
| `DJANGO_DEBUG` | Yes (`false`) | Disable debug mode in production |
| `DATABASE_URL` | Yes | PostgreSQL connection URL |
| `REDIS_URL` | Recommended | Redis URL for `RedisChannelLayer` & distributed rate limiting |
| `ALLOWED_HOSTS` | Yes | Comma-separated hosts (e.g. `.onrender.com`) |
| `CORS_ALLOWED_ORIGINS` | Yes | Exact frontend origin (e.g. `https://krikbuzz-live.vercel.app`) |
| `CSRF_TRUSTED_ORIGINS` | Yes | Exact frontend origin (`https://krikbuzz-live.vercel.app`) |
| `RUN_SIMULATOR` | Optional (`true`) | Enables the infinite `demo` ball simulator |
| `RUN_SIMULATOR_PROCESS` | Optional (`false`) | Set `true` only when running Redis + multi-process simulator |
| `LLM_PROVIDER` | Optional (`none`) | `none`, `openai`, or `gemini` (deterministic fallback always active if unset/failed) |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` | Optional | API key matching `LLM_PROVIDER` |
| `VITE_API_BASE_URL` | Yes (Vercel) | Deployed backend URL (`https://<service>.onrender.com`) |
| `VITE_WS_BASE_URL` | Yes (Vercel) | Deployed WebSocket URL (`wss://<service>.onrender.com`) |

---

## Free Deployment Guide (GitHub + Render + Vercel) — Stay Up Through Jan 31

### Step 1: Push to GitHub

```bash
git remote add origin https://github.com/saurabhB0970/krikbuzz-live.git
git branch -M main
git push -u origin main
```

### Step 2: Deploy Backend on Render (One-Click Blueprint)

1. Sign in to [Render](https://render.com) with GitHub.
2. Click **New → Blueprint** and select your `krikbuzz-live` repository.
3. Render automatically reads `render.yaml` and creates:
   - `krikbuzz-postgres` (Postgres free tier)
   - `krikbuzz-redis` (Redis free tier)
   - `krikbuzz-api` (Docker Daphne ASGI web service with `/api/health` check)
4. Provide your strong `SEED_ADMIN_PASSWORD` and `SEED_FAN_PASSWORD` when prompted, and leave `CORS_ALLOWED_ORIGINS` temporarily as `https://example.com` (we'll update it right after Vercel deploys).
5. Wait for `krikbuzz-api` to turn **Live** and confirm `https://<your-render-app>.onrender.com/api/health` returns `{"status":"ok"}`.

> **Important (uptime past 30 days / through Jan 31):** Render's free Postgres expires 30 days after creation. If you deploy before Jan 1 and want guaranteed uptime past Jan 31, point `DATABASE_URL` to a free permanent Postgres database on [Neon](https://neon.tech) or [Supabase](https://supabase.com) instead.

> **Keep-warm tip for Render Free Tier:** Free web services spin down after 15 min of idle traffic. To keep the demo responsive during evaluation, ping `https://<your-render-app>.onrender.com/api/health` every 10 minutes via a free uptime monitor (e.g., UptimeRobot or cron-job.org).

### Step 3: Deploy Frontend on Vercel

1. Sign in to [Vercel](https://vercel.com) with GitHub and import `krikbuzz-live`.
2. Set **Root Directory** to `frontend`.
3. Confirm Framework Preset is **Vite**, Build Command is `npm run build`, Output Directory is `dist`.
4. Add Environment Variables:
   - `VITE_API_BASE_URL` = `[https://krikbuzz-api-0hqz.onrender.com](https://krikbuzz-api-0hqz.onrender.com)`
   - `VITE_WS_BASE_URL` = `wss://krikbuzz-api-0hqz.onrender.com`
5. Click **Deploy**. Copy your production URL (e.g. `[https://krikbuzz-live.vercel.app](https://krikbuzz-live-mu-lemon.vercel.app/)`).

### Step 4: Finalize CORS / CSRF on Render

1. Open `krikbuzz-api` in Render → **Environment**.
2. Set BOTH:
   - `CORS_ALLOWED_ORIGINS` = `https://krikbuzz-live.vercel.app`
   - `CSRF_TRUSTED_ORIGINS` = `https://krikbuzz-live.vercel.app`
3. Save (Render auto-redeploys). Open your Vercel URL — live balls should stream instantly!

---

## AI Usage Log

| Area | How AI Was Used | Guardrails & Deterministic Fallback |
| --- | --- | --- |
| Live ball commentary | Generates 1 concise line per ball asynchronously (`ai_service.generate_ball_commentary`) | Receives ONLY that ball's JSON fields; never blocks WS fanout; deterministic template fallback when `LLM_PROVIDER=none` or API fails |
| Fan chat moderation | Checks chat messages for hate/harassment/profanity (`ai_service.moderate_chat_message`) | Regex/keyword + deobfuscation checks always run first; returns HTTP `422 {"moderated": true}` |
| Ask the Match Q&A | Answers fan questions from live match stats (`ai_service.answer_match_question`) | Passes ONLY DB-computed stats JSON; refuses weather/salary/future/unanswerable prompts with `grounded: false` |
| Innings Summary (G2) | Emits summary + 3 highlights on innings end (`ai_service.generate_innings_summary`) | Grounded strictly in computed innings totals, top batter, best bowler, boundaries, dots, extras |
