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

- `POST /api/advisor/routine`: morning, afternoon and evening schedule, alternatives, precautions, and commute tips.
- `POST /api/advisor/indoor`: outdoor-informed ventilation choice and practical mitigation actions; response explicitly states there are no indoor measurements.
- `POST /api/advisor/explain`: six plain-language pollutant descriptions, with current numeric observed values set from the backend report.
- `POST /api/advisor/chat`: bounded conversational response using the current report and supplied household context.

Missing key returns `503 ai_not_configured`; quota exhaustion returns `429 ai_rate_limited`; timeout returns `504 ai_timeout`; malformed model output and upstream failure return structured `502` errors. Validation failures use FastAPI's standard `422` response. The dashboard remains operational without Gemini.

## Frontend

Vite proxies `/api` to the local FastAPI server during development. In production, set `VITE_API_BASE_URL` to the backend origin and configure backend `CORS_ORIGINS`. The guide studio is a responsive editorial section with four selectable panels, empty/loading/error/retry states, and no credentials in client code.

## Deployment constraints

The backend currently uses process-local memory caches and has no database, persistent job system, authentication, or distributed limiter storage. Use a single worker for predictable rate limiting and cache behavior, or add shared storage before scaling. Put Gemini credentials in the backend platform's secret manager. A deployment is not performed or verified by this repository change.
