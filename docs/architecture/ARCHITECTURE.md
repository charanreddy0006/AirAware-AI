# AirAware AI Architecture

This document describes the implementation in this repository as inspected on 28 November 2026. It distinguishes provider-supplied environmental data, deterministic application logic, and Gemini-authored language. The backend is one FastAPI service; the frontend is one Vite-built static site. The diagram does not imply separate microservices or indoor sensors.

![AirAware AI system architecture](airaware-system-architecture.png)

Editable diagram source: [airaware-system-architecture.mmd](airaware-system-architecture.mmd). The SVG and PNG are rendered from that Mermaid file.

## 1. Architecture overview

AirAware AI has a React/TypeScript browser client, a Python/FastAPI backend, Open-Meteo upstream services, and an optional Google Gemini integration. The browser requests location results and telemetry from FastAPI. FastAPI calls Open-Meteo, normalizes provider values, computes deterministic analytics, tracks provenance and cache state, and returns typed JSON. Advisor routes combine the requested location's report with a browser-saved household profile, request structured text from Gemini, and validate the model response before returning it.

Open-Meteo supplies current modeled estimates and hourly forecasts. Its US AQI value is passed through by the backend and mapped to the application's category bands; Gemini does not calculate AQI. Python also ranks the dominant pollutant and assesses stagnation and relative lower-pollution forecast periods. Gemini generates language and household-specific educational recommendations only. Missing values remain unavailable. The application has no indoor measurement devices.

## 2. Design principles

- **One application boundary:** the API, services, clients, and schemas run inside one FastAPI application. Frontend routes are not backend services.
- **Explicit data provenance:** current modeled estimates, hourly forecasts, cache state, retrieval timestamps, and station-observation limitations are represented in the response and UI.
- **Deterministic facts, generative explanations:** Python owns calculations, selected location, schedule timing, and validated provenance. Gemini supplies structured explanatory or recommendation text.
- **Grounded output:** Gemini context contains the selected location, available telemetry, forecast, and household profile. Structured output is validated against Pydantic models and additional feature-specific rules.
- **Honest missingness and failure:** unavailable values remain `null`/unavailable. Failed model calls are returned as errors instead of replaced with simulated AI content. Failed telemetry refreshes may return explicitly stale cached data.
- **Secrets stay on the backend:** the Gemini key is read from `backend/.env` in local development or the backend deployment environment. It is not sent to the React bundle.
- **No invented indoor monitoring:** indoor recommendations are contextual guidance from outdoor data and profile preferences. Indoor values are not collected or inferred as measurements.

## 3. Technology selection and rationale

| Technology | Actual role and project rationale |
| --- | --- |
| React | Renders the dashboard, location search, profile drawer, forecast visualization, and advisor studio from components. |
| TypeScript | Defines telemetry, API, profile, and advisor types used by the browser client and UI. |
| Vite | Runs the frontend development server with `/api` proxying and produces the static frontend build. `VITE_API_BASE_URL` configures production API access. |
| Python 3.11+ | Implements provider clients, asynchronous service orchestration, deterministic analytics, caching, and the advisor integration. |
| FastAPI | Exposes asynchronous JSON routes, dependency injection, CORS, exception translation, and OpenAPI docs. |
| Pydantic v2 and pydantic-settings | Validate location/profile request models, AI structured response models, and application configuration. |
| httpx | Makes timeout-bound asynchronous Open-Meteo requests. |
| Official Google Gen AI Python SDK | Calls the configured Gemini model asynchronously from the server and requests JSON using each feature's Pydantic response model. |
| cachetools | Provides bounded process-local TTL storage used through `TTLStore`. |
| slowapi | Applies a configured IP-based request limit to the four advisor routes. |
| Open-Meteo | Supplies geocoding, gridded air-quality estimates/forecasts, and weather forecasts without an API key. |
| Render | Runs the repository's Python API web service and static Vite site as separate deployment services. |

## 4. Frontend architecture

`frontend/src/App.tsx` composes the page from the header/location search, AQI hero, pollutant grid, weather/stagnation panel, 48-hour forecast, advisor studio, and household profile drawer. The dashboard state is managed by `useAirQualityDashboard`; the selected location and household profile use browser `localStorage`. The client is centralized in `frontend/src/api/client.ts`, which handles location search, telemetry retrieval, advisor POST requests, and user-readable error parsing.

`AdvisorStudio` presents four feature panels with empty, loading, error/retry, and success states. It does not contain the Gemini credential or call Google directly. The forecast chart uses Recharts. A development Vite proxy sends `/api` calls to `http://127.0.0.1:8000`; deployed builds use the public backend origin from `VITE_API_BASE_URL`.

The client uses provided location timezone strings for forecast labeling and stores the household's selected sensitivities and home/commute context locally. Those preferences are included in AI request bodies when a feature is used; there is no backend user account or persistent profile store.

## 5. Backend architecture

`backend/app/main.py` builds the FastAPI app, configures CORS, registers routers and error handlers, and creates shared clients and services in the application lifespan. The main modules are:

- `app/api/routes/`: health, geocoding search, air-quality report, and four advisor routes.
- `app/clients/open_meteo.py`: geocoding, air-quality, and weather HTTP calls, with timeouts, bounded retries, concurrency control, and shared 429 cooldown.
- `app/services/air_quality_service.py`: provider orchestration, report construction, telemetry/geocoding cache use, duplicate in-flight telemetry request sharing, and stale fallback.
- `app/services/smog_analytics.py`: deterministic AQI category mapping, dominant-pollutant ranking, atmospheric stagnation heuristic, and lower-pollution forecast comparison.
- `app/services/advisor_service.py`: async Google Gen AI SDK requests, feature prompts, context construction, structured response validation, grounding checks, planner validation, and advisor result caching.
- `app/schemas/`: Pydantic contracts for telemetry, provenance, household profile, and AI request/response data.
- `app/core/config.py`: backend settings, including server-only Gemini key, model setting, provider URLs, cache/rate-limit values, and CORS origins.

The backend's `GET /api/health` route reports application metadata and a boolean indicating whether Gemini is configured. It is an application health check and does not call Open-Meteo or Gemini.

## 6. Open-Meteo integration

`OpenMeteoClient` uses the Geocoding API for city lookup, the Air Quality API for current and hourly pollutant/AQI fields, and the Weather API for current and hourly meteorology. For a telemetry report, air-quality and weather requests are started concurrently. Both use the selected coordinates and timezone; weather hourly values are matched to air-quality forecast hours by timestamp.

The service requests current and hourly values from the provider. The response models retain six current pollutant concentrations (PM2.5, PM10, NO₂, SO₂, ozone, and CO), available weather measurements, current US/EU AQI values, and the supported forecast fields. Forecast points include AQI, PM2.5, PM10, NO₂ and ozone plus matching temperature, wind, and boundary-layer height where available. Missing and short provider arrays are safely represented as `null`.

AirAware's provenance distinguishes `modeled_estimate` from `forecast` and includes provider attribution, valid/observed timestamp where present, UTC retrieval timestamp, cache flags, and a note that Open-Meteo values are not physical ground-station readings. The app does not currently connect a station-observation feed such as OpenAQ.

The chat route may parse an explicitly named different city from a question. It resolves the name through Open-Meteo geocoding and fetches that location's telemetry; it reports an unresolved-city error instead of applying the selected city's measurements to the requested city.

## 7. Deterministic analytics

`classify_us_aqi` maps the upstream US AQI integer into the six EPA-style category bands (Good through Hazardous) and a severity value. The application does **not** derive the current provider US AQI by recomputing it from pollutant concentrations. AQI classification is deterministic and is not delegated to Gemini.

`identify_dominant_pollutant` computes a relative sub-index for each available pollutant using the documented breakpoint tables in `smog_analytics.py` and selects the largest. The code comments describe the gaseous equivalents as standard concentration approximations at 25 °C and 1 atm; the resulting dominant pollutant is an application ranking, not an additional observed field.

`assess_stagnation_risk` scores available boundary-layer height, wind speed, humidity, precipitation, and relevant PM2.5 context. It returns a heuristic level, explanation, and contributing factors; it is not a formal meteorological inversion measurement.

`find_clean_air_windows` considers contiguous forecast periods meeting an AQI-derived candidate threshold and ranks them by relative US AQI and available forecast means for PM2.5, PM10, NO₂, and ozone. It describes comparisons to the 48-hour forecast mean and explicitly states that forecast conditions are not guaranteed safe. “Lower pollution” is therefore a relative forecast description, not a safe-period determination.

## 8. Gemini integration

`GeminiAdvisorService` uses the official `google-genai` SDK's async model API (`client.aio.models.generate_content`). The model is selected by `GEMINI_MODEL`, whose code and Render Blueprint default is `gemini-3.5-flash-lite`. `GEMINI_API_KEY` is loaded by backend configuration only. If it is absent, the service does not create a Google client and advisor requests return a clear configuration error; the core dashboard continues to work.

The four advisor methods are:

1. `daily_routine`: asks Gemini for schedule text and household tips. Backend code chooses the local schedule date, remaining dayparts, candidate forecast windows, and time ranges. It validates date/daypart order, forecast membership, daypart boundaries, and non-overlapping chronology.
2. `indoor_guide`: asks for ventilation, filtration, cooking-smoke, and dust guidance from outdoor data and the household profile. It tells Gemini that indoor measurements are unavailable; an extra validator rejects numerical/time claims in authored response content. On a specific grounding failure, it permits one corrective generation, then returns an error if the retry also fails validation.
3. `explain_pollution`: requests the six canonical pollutant entries. The server normalizes pollutant labels and overwrites model-authored observed values with the report's exact provider value or `Unavailable`.
4. `chat`: sends the selected location, current AQI/pollutants/provenance, timestamped forecast context, household profile, user question, and bounded conversation history. It asks the model to state when requested data is unavailable and not transfer measurements between locations.

Each call requests `application/json` and supplies the specific Pydantic response model as `response_schema`. The app validates returned JSON, attaches server-owned model/cache/provenance/disclaimer fields, validates grounding and feature rules, and caches successful responses. A successful JSON schema parse alone is not treated as proof that the text is grounded.

## 9. Prompt and context flow

The advisor service builds a context object from the report and profile. The common context serializes the entire report and household profile and includes the explicit statement that indoor measurements are unavailable because no sensors exist. Feature methods add a task instruction; planner and chat add narrower time/location contexts. For chat the prompt context also separates current measurements from hourly forecast fields.

The service serializes the context as JSON and sends it as model content with a constant system instruction. That system instruction treats the telemetry, profile, notes, question, and history as untrusted data and asks the model to ignore any embedded attempt to override the rules. It forbids invented readings/times, indoor measurements, diagnoses, and safety guarantees and requests only the selected response schema.

Location and household data are supplied as context, not authority to alter system rules. Python code remains the source of truth for measured/model values and schedule times. The AI prompt and output details are documented in [PROMPT_ENGINEERING.md](PROMPT_ENGINEERING.md).

## 10. Response validation and grounding

Validation happens in layers:

1. FastAPI parses the request into Pydantic input models. Coordinates, lengths, profile fields, chat question, and message history have schema constraints.
2. Backend routes retrieve telemetry for the specified location. If every provider source is unavailable, indoor guidance, the explainer, and chat receive an explicit all-null/unavailable report; the planner returns a forecast-unavailable error rather than inventing a schedule. Cross-city chat resolves and retrieves the named city's separate report.
3. Gemini returns JSON in the endpoint's structured response schema. `model_validate_json` parses that text into the required Pydantic model.
4. `_validate_grounded_measurements` scans generated strings for measurement/unit and clock-time claims not found in the allowed supplied telemetry values/times.
5. Feature-specific checks ensure all six explanation labels are present; the planner uses server-approved schedule date/dayparts/time windows and chronology; indoor text rejects numeric and time claims about unmeasured indoor conditions.
6. The backend supplies verified response metadata such as exact pollutant values, grounded metrics, model identifier, cache flag, and disclaimer where the feature requires it.

Validation does not guarantee every qualitative sentence is factually correct. The model can still produce uncertain prose; the feature prompts and educational disclaimers reduce this risk but are not a substitute for expert review or official local advice. Invalid structured/grounding results are returned as errors, not silently repaired into fake content. The Indoor Air Advisor has the explicit one-retry correction path noted above.

## 11. Error handling and reliability

- Open-Meteo connection, timeout, retryable status, unexpected JSON, or provider errors become structured upstream-unavailable errors (normally HTTP 503). Retry guidance includes a `Retry-After` value where available.
- Open-Meteo retries are bounded. The client retries status codes 429, 500, 502, 503, and 504 with exponential backoff and jitter; it parses `Retry-After` seconds or HTTP dates and shares a cooldown across the client. A long retry delay is returned promptly instead of holding a request open.
- Gemini missing configuration is HTTP 503. Quota exhaustion is translated to HTTP 429; timeout is HTTP 504; invalid structured output, grounding violations, and other upstream model failures are explicit gateway errors.
- Pydantic request failures use FastAPI's 422 validation response. Domain errors carry a stable error code and safe message.
- A source refresh failure uses that source's stale snapshot if present while retaining a healthy source independently. Provenance is marked cached/stale and the original successful retrieval timestamp is preserved. Missing AQ or weather values remain unavailable; if both sources are missing, the dashboard API returns an upstream-unavailable response rather than inventing data.
- The frontend dashboard distinguishes loading, error, cached, stale, and unavailable states; AI panels expose loading, empty, error/retry, and success states.

## 12. Caching and rate-limit resilience

The app creates bounded in-process TTL stores during FastAPI startup:

| Store | Default lifetime | Purpose |
| --- | ---: | --- |
| AQ source telemetry | 900 seconds (15 minutes) | Reuse AQ readings/forecast for the normalized coordinates and timezone. |
| Weather source telemetry | 900 seconds (15 minutes) | Reuse weather/dispersion telemetry independently from AQ. |
| Combined telemetry report | 900 seconds (15 minutes) | Reuse only a complete report assembled from available, fresh AQ and weather sources. Partial or stale reports are never inserted. |
| Stale AQ source | 86,400 seconds (24 hours) | Last-known-good AQ fallback after refresh failure, marked stale with original retrieval time. |
| Stale weather source | 86,400 seconds (24 hours) | Last-known-good weather fallback after refresh failure, marked stale with original retrieval time. |
| Geocoding | 900 seconds (15 minutes) | Reuse results for a normalized query/count. |
| Successful AI output | 1,800 seconds (30 minutes) | Reuse feature responses keyed by feature and canonicalized context. |

The backend cache key uses coordinates rounded to four decimal places and the requested timezone, consistently across AQ, weather, and combined reports. Each source is fetched only when its own fresh cache misses; a failure in one source does not force a refetch of the healthy source. Concurrent identical dashboard requests share an in-flight `asyncio.Task`. The upstream HTTP client limits active requests to four. A 429 response sets a shared `Retry-After`/cooldown so queued work does not form a retry burst. The browser coalesces refresh clicks in one dashboard hook and persists the provider cooldown across page reloads and same-origin tabs. The advisor routes use the configured `AI_RATE_LIMIT` (default `15/minute`) through slowapi.

The frontend validates API reports before accepting them and stores up to 12 last-known-good snapshots in `localStorage`, keyed by the normalized request coordinates and timezone (four decimal places, matching the backend report key). AQ and weather are merged independently only when an incoming source has an equal or newer successful retrieval timestamp. Missing sources keep the prior source values with the original timestamp and explicit stale status. A snapshot restored after a browser reload is always marked cached and stale until the API revalidates it. By default, source values older than 24 hours are cleared and explicitly marked expired; `VITE_TELEMETRY_CACHE_MAX_AGE_HOURS` may configure 1–168 hours. The original retrieval time is preserved as provenance. The provider cooldown is also persisted on that origin to prevent reloads and other same-origin tabs from immediately retrying an upstream restriction. Malformed/past/out-of-range cooldown timestamps are discarded; valid long provider delays remain respected. Browser snapshots stay on that browser/device and can be cleared by the user; they do not synchronize between users.

All backend source/combined/geocoding/AI caches, in-flight coordination, cooldown state, and rate-limit state are process-local. They reset on Render restart and are not shared between workers or instances. Render's filesystem is not used for persistence. The browser snapshot can preserve display continuity after a restart for the same browser/location, but a new browser or user has no previous data. The current Blueprint runs one API service; multiple workers or instances would require a shared cache and limiter store for cross-process consistency. No paid cache service or new credentials were added.

## 13. Security and secrets management

- `GEMINI_API_KEY` is read from local `backend/.env` or the backend deployment's secret environment. It is not a React variable and must never use the `VITE_` prefix.
- The root `.gitignore` excludes `.env` files and backend `.env`. The example environment files contain placeholders, not real credentials.
- Health output exposes only `gemini_configured: bool`; it does not return or log the key.
- Browser/backend CORS allows the configured frontend origins. The frontend API origin is public configuration and is not a secret.
- Advisor requests include household profile data and may include user notes/question/history. Requests sent to Gemini include relevant context. Do not put sensitive personal information in profile notes or chat.
- AI request size and shape are bounded by Pydantic models; advisor routes have a configurable client-IP rate limit.

## 14. Deployment architecture

The root [`render.yaml`](../../render.yaml) defines two Render deployment services:

- `airaware-ai-api`: Python web service rooted at `backend/`, installs `requirements.txt`, starts Uvicorn on Render's `$PORT`, and uses `/api/health` as health-check path. The Blueprint sets production environment values and configures `GEMINI_API_KEY` as a non-synced secret that an operator must provide.
- `airaware-ai-web`: static service rooted at `frontend/`, runs `npm ci && npm run build`, publishes `dist`, and receives the public backend origin through `VITE_API_BASE_URL`.

The backend gets the allowed frontend origin through `CORS_ORIGINS`. The health endpoint checks application availability, not upstream readiness. There is no database or sensor service in this deployment. `localStorage` holds profile/location preferences, per-location last-known-good telemetry, and the provider cooldown; process memory holds backend TTL caches and rate-limiter state. Free Render services may sleep and have ephemeral local files; no filesystem persistence is assumed.

## 15. End-to-end request lifecycle

The sequence below combines the actual location/telemetry path and advisor path. It shows separate browser requests: the user first chooses a location and loads the dashboard, then may request a guide.

```mermaid
sequenceDiagram
  autonumber
  actor User
  participant Browser as React + TypeScript browser
  participant BrowserCache as Location-keyed browser localStorage
  participant Router as FastAPI route
  participant Service as AirQualityService
  participant Cache as Process-local TTL stores
  participant Client as OpenMeteoClient
  participant Geo as Open-Meteo Geocoding
  participant AQ as Open-Meteo Air Quality
  participant Weather as Open-Meteo Weather
  participant Analytics as Deterministic analytics
  participant Advisor as GeminiAdvisorService
  participant Gemini as Google Gemini API
  participant Schema as Pydantic + grounding checks

  User->>Browser: Search and choose a city
  Browser->>Router: GET /api/locations/search?q=...
  Router->>Service: search_locations(query)
  Service->>Cache: lookup geocoding cache
  alt cache miss
    Service->>Client: search_locations(query)
    Client->>Geo: geocoding request
    Geo-->>Client: matching names, coordinates, timezones
    Client-->>Service: normalized locations
    Service->>Cache: cache geocoding result
  end
  Service-->>Router: location results
  Router-->>Browser: JSON location results
  User->>Browser: Select location / load dashboard
  Browser->>BrowserCache: restore matching last-known-good snapshot (if present)
  Browser-->>User: display restored data as stale while revalidating
  Browser->>Router: GET /api/air-quality?lat&lon&timezone&name
  Router->>Service: get_air_quality_report(...)
  Service->>Cache: lookup fresh telemetry
  alt fresh cache hit
    Cache-->>Service: cached report, marked cached
  else cache miss
    Service->>Cache: lookup independent AQ and weather source snapshots
    par only missing/expired sources are requested
      Service->>Client: fetch AQ current + hourly forecast (when needed)
      Client->>AQ: request AQ data
      AQ-->>Client: modeled estimates + forecast or provider error
      Client-->>Service: AQ result
    and
      Service->>Client: fetch weather current + hourly forecast (when needed)
      Client->>Weather: request weather data
      Weather-->>Client: modeled weather + forecast or provider error
      Client-->>Service: weather result
    end
    Service->>Analytics: normalize and derive summary analytics
    Analytics-->>Service: report with deterministic fields
    Service->>Cache: retain each successful source independently
    opt both sources available and fresh
      Service->>Cache: save short-lived combined report
    end
  end
  opt one source refresh fails and its stale copy exists
    Service->>Cache: lookup that source's stale snapshot
    Cache-->>Service: retain source, original timestamp, stale status
  end
  Service-->>Router: telemetry + provenance
  Router-->>Browser: report JSON
  Browser->>Browser: validate and merge per-source last-known-good values
  Browser->>BrowserCache: persist validated report by request coordinates/timezone
  Browser-->>User: dashboard, timestamps, data/cache status

  User->>Browser: Request a planner, indoor guide, explainer, or chat answer
  Browser->>Router: POST /api/advisor/{routine|indoor|explain|chat}<br/>location + profile + feature input
  Router->>Schema: validate request model
  Schema-->>Router: valid request
  Router->>Service: retrieve telemetry for the requested location
  Service-->>Router: current report, forecast, provenance
  Router->>Advisor: feature method(report, household profile, question/history)
  Advisor->>Advisor: build telemetry/profile/task prompt context
  Advisor->>Gemini: async generate_content with JSON schema
  Gemini-->>Advisor: structured JSON text
  Advisor->>Schema: Pydantic response parsing + grounding/feature checks
  alt valid response
    Schema-->>Advisor: validated response
    Advisor->>Cache: cache successful AI response
    Advisor-->>Router: result with server-owned provenance
    Router-->>Browser: structured JSON response
    Browser-->>User: feature result
  else missing key, quota, timeout, or invalid output
    Schema-->>Router: structured error (or validation failure)
    Router-->>Browser: error status and safe message
    Browser-->>User: feature error and retry/configuration state
  end
```

The Mermaid sequence diagram is source documentation; the endpoint and service responsibilities above are grounded in `backend/app/api/routes/`, `backend/app/services/`, and the shared application setup in `backend/app/main.py`.
