# AirAware AI

AirAware is an environmental intelligence publication for everyday decisions during polluted-air episodes. It combines Open-Meteo outdoor model estimates and forecasts with deterministic AQI analytics, household preferences, and optional Gemini-powered educational guidance.

## What works

- Search locations and display modeled current AQI, six pollutant estimates, weather, atmospheric stagnation risk, and hourly forecast.
- Show data provenance, cached/live/stale state, and the last successful retrieval. Missing upstream values remain unavailable.
- Save household sensitivities and home/commute context in browser `localStorage`.
- With a server-side Gemini key configured, create a family daily planner, an indoor mitigation guide, a pollutant explainer, and a telemetry-grounded chat assistant.
- The family planner uses the selected place's local date/time and remaining hourly forecast; chat resolves an explicitly named other city through Open-Meteo before answering.
- Continue to use the environmental dashboard when Gemini is not configured. AI actions return a clear configuration message instead of synthetic advice.

Open-Meteo values are gridded modeled estimates and forecasts, not physical station observations. AirAware has no indoor sensors. AI guidance is educational, is not a diagnosis, and is not a substitute for local official advisories.

## Architecture

- `backend/`: Python 3.11+, FastAPI, Pydantic, Open-Meteo client, deterministic analytics, in-memory TTL caches, IANA timezone data, and the async Google Gen AI advisor.
- `frontend/`: React, TypeScript, Vite, Tailwind CSS, Recharts, and Lucide icons.
- `docs/architecture.md`: request flow, security boundaries, and deployment notes.
- `docs/implementation-plan.md`: phased scope and completion status.

The Gemini API key is loaded only from `backend/.env`. Never place it in React, a `VITE_*` variable, a public deployment setting, or source control.

## Local installation

### Backend

```powershell
py -3.11 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m pip install -e "backend[dev]"
Copy-Item backend\.env.example backend\.env
```

Edit `backend/.env`. Set `GEMINI_API_KEY` to a key from Google AI Studio to enable the advisor. Leave it blank to run the dashboard without AI. Keep `GEMINI_MODEL` configurable for the account/model available to you. The example file contains no credentials. `tzdata` supplies IANA time-zone rules on Windows; Linux and macOS installations generally use their system timezone database.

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
| `POST` | `/api/advisor/routine` | Dated local-time planner for the remaining dayparts |
| `POST` | `/api/advisor/indoor` | Outdoor-telemetry-informed indoor mitigation guide |
| `POST` | `/api/advisor/explain` | Plain-language explanations for six pollutants |
| `POST` | `/api/advisor/chat` | Grounded question and answer with bounded conversation history |

The four Gemini guides are the daily family planner, indoor air advisor, six-pollutant explainer, and grounded chat. They receive the selected location and available modeled outdoor telemetry/forecast, plus household preferences. The chat can resolve an explicitly named different city using Open-Meteo geocoding and retrieves that city's own telemetry; unresolved names return a clear error rather than reusing the selected city's values.

The planner labels its local schedule date and only includes remaining dayparts. It uses supplied hourly AQI and available PM2.5, PM10, NO2, and ozone forecasts, with unavailable values left null. It validates the generated date, time ranges, forecast membership, and chronology. Lower-pollution windows are relative forecast comparisons, never declarations of safe conditions. Open-Meteo values are gridded model estimates/forecasts, not local station readings. No indoor sensor data is collected. Gemini guidance is educational, can be unavailable due to quota or model errors, and does not provide diagnosis or replace official advisories.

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

## Deployment: Render

The repository includes a Render Blueprint in `render.yaml` for a Python web service and a static Vite site. It uses the free tier for setup and evaluation. Render currently describes free web services as suitable for hobby projects and previews rather than production: they spin down after 15 minutes without inbound traffic, take about a minute to wake, can restart, and have ephemeral filesystems ([Render free service limits](https://render.com/docs/free)). The React static site is free to host ([Render static sites](https://render.com/docs/static-sites)). For dependable public service uptime, use a paid always-on backend plan.

### Deploy with the Blueprint

1. Push this repository to a Git provider connected to Render. In Render, choose **New + → Blueprint**, select the repository, and use its root `render.yaml`.
2. During the initial Blueprint setup, provide `GEMINI_API_KEY` when Render prompts for the `sync: false` secret. Add the key only to the `airaware-ai-api` service. Never set it on the static site or in a `VITE_*` variable. `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`; change it on the API service only if your Google AI Studio account uses another supported model.
3. Let Render create both services. Confirm the actual public origins shown in their dashboards. The Blueprint expects `https://airaware-ai-api.onrender.com` and `https://airaware-ai-web.onrender.com`. If Render assigns a different hostname, set the API service's `CORS_ORIGINS` to the exact static-site origin and the static site's `VITE_API_BASE_URL` to the exact API origin, with no trailing slash. Redeploy the API and rebuild/redeploy the static site after changing these values.
4. Confirm the API service has health check path `/api/health`. The endpoint checks application availability and exposes only a boolean Gemini-configured status; it does not prove Open-Meteo or Gemini upstream availability.

The Blueprint syntax and HTTP health-check configuration follow Render's [Blueprint specification](https://render.com/docs/blueprint-spec) and [health-check documentation](https://render.com/docs/health-checks). A Blueprint does not deploy until you connect the repository and confirm the services/environment values in Render.

### Environment variables

Set these in the **backend web service** on Render:

| Variable | Value |
| --- | --- |
| `GEMINI_API_KEY` | Secret from Google AI Studio; add through Render's secret/environment UI only |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` |
| `APP_ENV` | `production` |
| `DEBUG` | `false` |
| `CORS_ORIGINS` | Exact frontend origin, e.g. `https://airaware-ai-web.onrender.com` |
| `HTTP_TIMEOUT_SECONDS` | `10.0` (default) |
| `AI_RATE_LIMIT` | `15/minute` (default) |
| `AI_CACHE_TTL_SECONDS` | `1800` (default) |
| `TELEMETRY_CACHE_TTL_SECONDS` | `900` (default) |

Set this **build-time, public** variable on the frontend static site:

| Variable | Value |
| --- | --- |
| `VITE_API_BASE_URL` | Backend HTTPS origin, e.g. `https://airaware-ai-api.onrender.com`; no `/api` suffix or trailing slash |

Vite embeds `VITE_*` values in the public JavaScript bundle. It is safe for the backend base URL, never for credentials.

### Production verification

After both services deploy, set the actual origins in PowerShell and verify the endpoints. Run the following from a trusted terminal; replace both placeholder origins with those shown in Render:

```powershell
$BackendOrigin = "https://airaware-ai-api.onrender.com"
$FrontendOrigin = "https://airaware-ai-web.onrender.com"

Invoke-RestMethod "$BackendOrigin/api/health" |
  Select-Object status, gemini_configured
Invoke-RestMethod "$BackendOrigin/api/locations/search?q=Tirupati"
$report = Invoke-RestMethod "$BackendOrigin/api/air-quality?lat=13.63&lon=79.42&timezone=Asia%2FKolkata&name=Tirupati"
$report.current_us_aqi
$report.hourly_forecast.Count

$payload = @{
  latitude = 22.29161
  longitude = 70.79322
  location_name = "Rajkot"
  timezone = "Asia/Kolkata"
  profile = @{ sensitivities = @("children") }
}
$json = $payload | ConvertTo-Json -Depth 8
foreach ($feature in @("routine", "indoor", "explain")) {
  Invoke-RestMethod -Method Post -Uri "$BackendOrigin/api/advisor/$feature" `
    -ContentType "application/json" -Body $json
}
$chatPayload = $payload.Clone()
$chatPayload.question = "Can you explain Rajkot's air quality?"
$chatPayload.history = @()
Invoke-RestMethod -Method Post -Uri "$BackendOrigin/api/advisor/chat" `
  -ContentType "application/json" -Body ($chatPayload | ConvertTo-Json -Depth 8)

$cors = Invoke-WebRequest -Method Options -Uri "$BackendOrigin/api/health" `
  -Headers @{ Origin = $FrontendOrigin; "Access-Control-Request-Method" = "GET" }
$cors.Headers["Access-Control-Allow-Origin"]
Invoke-WebRequest $FrontendOrigin
```

Then open the static site and check browser network requests for the configured API origin and successful CORS responses. Check the health response's `gemini_configured` boolean without exposing the key, test all four AI routes with real quota, test city search and forecast response shape, and exercise mobile layout and refresh/error handling. In a separate staging service only, verify that an unset Gemini key returns the expected configuration error; do not remove the production secret to test missing-key behavior. Automated tests cover missing-key and quota error translation. Free API instances may cold-start; allow up to about a minute after idle. No deployment or production URL is claimed until these steps pass against the live services.

## Data and health note

US AQI categories are shown with the modeled upstream index. Forecast windows compare forecast periods and do not guarantee that outdoor activity is safe. Follow local environmental-health guidance, particularly for sensitive household members.
