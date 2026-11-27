# AirAware AI architecture

## Runtime

```text
Browser (React + TypeScript)
  ├─ GET /api/locations/search ─────────────── FastAPI ── Open-Meteo Geocoding
  ├─ GET /api/air-quality ─────────────────── FastAPI ── Open-Meteo AQ + Weather
  └─ POST /api/advisor/{routine,indoor,explain,chat}
       └─ FastAPI validates request
          ├─ retrieves current modeled outdoor telemetry
          ├─ supplies telemetry + browser-saved household profile to Gemini
          └─ validates structured response, adds server-owned provenance,
             and caches successful response in process memory
```

## Data boundaries

- Open-Meteo is the source for gridded modeled current air quality and forecasts. It does not provide AirAware with physical station observations or indoor measurements.
- Missing pollutants remain `null`; the UI says unavailable. AQI category, dominant pollutant, stagnation assessment, and forecast windows are calculated deterministically in the backend.
- The client stores its household profile and selected location in localStorage. These preferences are sent in bounded POST bodies; there is no user account or server-side profile database.
- `GEMINI_API_KEY` is read only from `backend/.env` or the backend process secret environment. It is never delivered to the browser. `/api/health` exposes only a boolean configured status.
- Gemini receives telemetry and profile JSON as untrusted context. A fixed system instruction says to ignore instructions embedded in that context, use only supplied readings, and avoid diagnoses. The API requires Pydantic structured output, replaces model-reported numeric pollutant labels with exact backend values, and returns explicit errors for invalid, timed out, rate-limited, or unavailable output. No generated response is fabricated when Gemini fails.
- The advisor rate limit is configured by `AI_RATE_LIMIT`; `AI_CACHE_TTL_SECONDS` sets the in-memory response cache. Telemetry has a separate TTL. Both caches are per process, bounded, and reset on restart; use shared infrastructure before deploying multiple workers if consistent cross-worker caching is required.

## API contracts

All advisor routes accept location coordinates, optional name/timezone and a `HouseholdProfile` object. Routine, indoor, and explanation routes retrieve the matching telemetry report before generating advice. Chat additionally accepts a 2–600 character question and at most eight bounded history messages. Coordinates, profile fields, message lengths, and response shapes are validated by Pydantic.

- `POST /api/advisor/routine`: dated local-time schedule for remaining dayparts, validated against the selected date's future forecast.
- `POST /api/advisor/indoor`: outdoor-informed ventilation choice and practical mitigation actions; response explicitly states there are no indoor measurements.
- `POST /api/advisor/explain`: six plain-language pollutant descriptions, with current numeric observed values set from the backend report.
- `POST /api/advisor/chat`: bounded conversational response using explicit location/current/forecast context. An explicitly named different city is resolved through Open-Meteo and receives a separate telemetry fetch; unmatched names return an error rather than using the selected city's readings.

The planner receives local wall time, the target schedule date, remaining dayparts, and future hourly AQI/PM2.5/PM10/NO2/ozone values where supplied. Server validation rejects past activities, ranges outside the chosen date's forecast, wrong dayparts, and unordered/overlapping blocks. Windows installs include the `tzdata` package so `zoneinfo` can resolve IANA time zones.

Missing key returns `503 ai_not_configured`; quota exhaustion returns `429 ai_rate_limited`; timeout returns `504 ai_timeout`; malformed model output and upstream failure return structured `502` errors. Validation failures use FastAPI's standard `422` response. The dashboard remains operational without Gemini.

## Frontend

Vite proxies `/api` to the local FastAPI server during development. In production, set `VITE_API_BASE_URL` to the backend origin and configure backend `CORS_ORIGINS`. The guide studio is a responsive editorial section with four selectable panels, empty/loading/error/retry states, and no credentials in client code.

## Deployment constraints

The backend currently uses process-local memory caches and has no database, persistent job system, authentication, or distributed limiter storage. Use a single worker for predictable rate limiting and cache behavior, or add shared storage before scaling. Put Gemini credentials in the backend platform's secret manager. A deployment is not performed or verified by this repository change.

## Render production configuration

The repository-root `render.yaml` defines a Render Python web service (`backend/`) and a Render static site (`frontend/`). The API service installs runtime dependencies from `backend/requirements.txt`, binds to Render's `$PORT`, and uses `/api/health` for an HTTP health check. The frontend is built with `npm ci && npm run build` and publishes `frontend/dist`.

`GEMINI_API_KEY` is a Blueprint `sync: false` secret and must be entered in Render for the backend service only. `GEMINI_MODEL`, `APP_ENV`, `DEBUG`, and `CORS_ORIGINS` are backend environment variables. `VITE_API_BASE_URL` is a public frontend build variable containing the API's HTTPS origin; it must never contain credentials. Render-assigned hostnames should be confirmed after creation, then the frontend variable and backend CORS origin must be kept in sync. The API health check indicates process/application availability, not upstream Open-Meteo or Gemini readiness.

The Blueprint uses free service plans for an MVP/demo. Render free web services can spin down while idle, take time to wake, restart, and have ephemeral filesystems. This app does not persist user profiles server-side; profiles stay in browser localStorage. Its caches and advisor rate limiter are in process memory, so horizontal scaling requires shared infrastructure. A paid always-on backend is recommended when availability matters. See the deployment checklist and post-deploy verification commands in the README.
