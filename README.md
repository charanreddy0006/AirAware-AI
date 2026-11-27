# AirAware AI

AirAware is an environmental intelligence publication for everyday decisions during polluted-air episodes. It combines Open-Meteo outdoor model estimates and forecasts with deterministic AQI analytics, household preferences, and optional Gemini-powered educational guidance.

## What works

- Search locations and display modeled current AQI, six pollutant estimates, weather, atmospheric stagnation risk, and hourly forecast.
- Show data provenance, cached/live/stale state, and the last successful retrieval. Missing upstream values remain unavailable.
- Save household sensitivities and home/commute context in browser `localStorage`.
- With a server-side Gemini key configured, create a family daily planner, an indoor mitigation guide, a pollutant explainer, and a telemetry-grounded chat assistant.
- Continue to use the environmental dashboard when Gemini is not configured. AI actions return a clear configuration message instead of synthetic advice.

Open-Meteo values are gridded modeled estimates and forecasts, not physical station observations. AirAware has no indoor sensors. AI guidance is educational, is not a diagnosis, and is not a substitute for local official advisories.

## Architecture

- `backend/`: Python 3.11+, FastAPI, Pydantic, Open-Meteo client, deterministic analytics, in-memory TTL caches, and the async Google Gen AI advisor.
- `frontend/`: React, TypeScript, Vite, Tailwind CSS, Recharts, and Lucide icons.
- `docs/architecture.md`: request flow, security boundaries, and deployment notes.
- `docs/implementation-plan.md`: phased scope and completion status.

The Gemini API key is loaded only from `backend/.env`. Never place it in React, a `VITE_*` variable, a public deployment setting, or source control.

## Local installation

### Backend

```powershell
py -3.11 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
```

Edit `backend/.env`. Set `GEMINI_API_KEY` to a key from Google AI Studio to enable the advisor. Leave it blank to run the dashboard without AI. Keep `GEMINI_MODEL` configurable for the account/model available to you. The example file contains no credentials.

Start FastAPI from the repository root:

```powershell
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

### Frontend

```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```

Open the Vite URL printed by the command (normally `http://localhost:5173`). Vite proxies `/api` to `http://127.0.0.1:8000` in development.

## Configuration

`backend/.env` supports:

| Variable | Purpose | Example |
| --- | --- | --- |
| `GEMINI_API_KEY` | Server-side Google AI Studio credential; blank disables AI routes | *(secret; do not commit)* |
| `GEMINI_MODEL` | Gemini model identifier | `gemini-3.5-flash-lite` |
| `HTTP_TIMEOUT_SECONDS` | Upstream request timeout, including Gemini transport | `10.0` |
| `AI_CACHE_TTL_SECONDS` | In-memory advisor response TTL | `1800` |
| `AI_RATE_LIMIT` | Per-IP advisor API rate limit | `15/minute` |
| `TELEMETRY_CACHE_TTL_SECONDS` | Outdoor telemetry and geocoding TTL | `900` |
| `CORS_ORIGINS` | Comma-separated allowed browser origins | `https://airaware.example` |
| `APP_ENV`, `APP_VERSION`, `DEBUG` | Runtime metadata and debug mode | `production`, `0.1.0`, `false` |

The backend reads its secret environment file from `backend/.env`. `DEBUG` accepts common true/false and deployment labels such as `release` and `production`.

## API

OpenAPI documentation is available at `/docs` while the backend is running.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Service and non-sensitive Gemini configuration readiness |
| `GET` | `/api/locations/search?q=Tirupati` | Open-Meteo geocoding results |
| `GET` | `/api/air-quality?lat=13.63&lon=79.42&timezone=Asia/Kolkata` | Modeled current conditions and forecast |
| `POST` | `/api/advisor/routine` | Family morning/afternoon/evening planner |
| `POST` | `/api/advisor/indoor` | Outdoor-telemetry-informed indoor mitigation guide |
| `POST` | `/api/advisor/explain` | Plain-language explanations for six pollutants |
| `POST` | `/api/advisor/chat` | Grounded question and answer with bounded conversation history |

Advisor POST bodies include latitude, longitude, optional `location_name` and `timezone`, plus a `profile` object. Chat also requires `question` and accepts up to eight bounded history messages. Invalid requests receive FastAPI validation errors. Missing credentials return HTTP 503 with `ai_not_configured`; Gemini quota exhaustion returns HTTP 429. Structured output and timeout/upstream failures are returned explicitly. The app does not replace failed Gemini calls with pretend AI content.

## Verification

Run from the repository root:

```powershell
$env:DEBUG = "release"
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
backend\.venv\Scripts\ruff.exe check backend\app backend\tests
npm --prefix frontend test
npm --prefix frontend run build
```

AI tests use a fake SDK transport and do not require a live key. A real Gemini request requires a valid secret in `backend/.env` and available account quota. Telemetry integration tests are mocked; live Open-Meteo availability is external to these tests.

## Deployment

1. Deploy the backend as a Python 3.11+ web service. Install with `pip install -r backend/requirements.txt`; start with `python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT` (adapt `$PORT` to the host's shell/command syntax).
2. Configure `GEMINI_API_KEY`, `GEMINI_MODEL`, `CORS_ORIGINS`, `APP_ENV=production`, and `DEBUG=false` in the backend host's secret/environment settings. Do not commit `backend/.env` or set the key on the frontend host.
3. Build the frontend with `VITE_API_BASE_URL` set to the deployed backend origin, for example `https://api.example.com`, and `npm run build` from `frontend/`.
4. Host `frontend/dist` on a static host and allow the site's origin in the backend `CORS_ORIGINS`. Ensure `/api` requests reach the backend and the frontend host serves the SPA entry point for navigation.
5. Verify `/api/health`, browser network requests, AI missing/configured-key behavior, CORS, provider reachability, and logs on the deployed services. This repository does not claim a deployment has been performed.

## Data and health note

US AQI categories are shown with the modeled upstream index. Forecast windows compare forecast periods and do not guarantee that outdoor activity is safe. Follow local environmental-health guidance, particularly for sensitive household members.
