# AirAware AI

**Environmental intelligence for everyday decisions in polluted cities.**

AirAware AI turns modeled outdoor air-quality and weather data into an understandable city dashboard and household-focused guidance. It brings together current US AQI, six pollutant estimates, weather and atmospheric dispersion context, a 48-hour forecast, and four optional Gemini-powered guides. The application is built for **PromptWars: Virtual — Main Challenge 06: Urban Air Quality Assistant**.

| | |
| --- | --- |
| **Live application** | [airaware-ai-web.onrender.com](https://airaware-ai-web.onrender.com) |
| **Backend API documentation** | [airaware-ai-api.onrender.com/docs](https://airaware-ai-api.onrender.com/docs) |
| **API health** | [/api/health](https://airaware-ai-api.onrender.com/api/health) |
| **GitHub** | [charanreddy0006/AirAware-AI](https://github.com/charanreddy0006/AirAware-AI) |
| **Challenge** | PromptWars: Virtual — Main Challenge 06 |

> AirAware reports Open-Meteo gridded modeled estimates and forecasts, not physical monitoring-station observations. It has no indoor air sensors. Its guidance is educational and is not medical advice or a substitute for local official advisories.

## Application screenshots

The following original application screenshots are included from the project workspace. The files are copied without image alteration into `docs/screenshots/` and embedded with relative paths.

| Dashboard and AQI | Pollutants and weather |
| --- | --- |
| ![AirAware dashboard and current AQI](docs/screenshots/dashboard-overview.png) | ![Pollutant estimates and weather dispersion](docs/screenshots/pollutants-weather.png) |

| 48-hour US AQI forecast | PM2.5 forecast |
| --- | --- |
| ![48-hour US AQI forecast with lower-pollution comparisons](docs/screenshots/forecast-aqi.png) | ![48-hour PM2.5 forecast](docs/screenshots/forecast-pm25.png) |

| Family planner: empty state | Family planner: generated plan |
| --- | --- |
| ![Family Daily Planner before generation](docs/screenshots/family-planner-empty.png) | ![Generated Family Daily Planner](docs/screenshots/family-planner.png) |

| Indoor Air Advisor | Pollution Explainer |
| --- | --- |
| ![Indoor Air Advisor guidance](docs/screenshots/indoor-advisor.png) | ![Pollution Explainer](docs/screenshots/pollution-explainer.png) |

| Grounded AI chat |
| --- |
| ![AirAware grounded chat assistant](docs/screenshots/ai-chat.png) |

## The problem

Urban air pollution is reported through indices, pollutant names, units, and forecasts that can be difficult to interpret together. A single city value also cannot describe every street, home, or household. Families need to understand what is available, what is uncertain, and how conditions may change through the day.

AirAware presents the available modeled outdoor conditions with their source, data type, retrieval time, and cache state. Deterministic calculations summarize AQI categories, dominant pollutant, atmospheric stagnation risk, and relative forecast windows. Optional AI guides explain the data in plain language and adapt educational suggestions to household preferences, while keeping missing measurements and indoor conditions explicit.

## Project objectives

- Make city-level modeled air-quality information easier to find and interpret.
- Show six pollutant estimates and current AQI alongside weather and forecast context.
- Preserve data provenance and distinguish live, cached, stale, forecast, and unavailable information.
- Offer practical educational guidance that accounts for household sensitivities and circumstances.
- Keep measurements and deterministic calculations in application code; use Gemini for structured language generation, not as a source of live environmental facts.
- Keep the dashboard useful when Gemini is not configured or unavailable.

## Key features

- **City search and location selection:** Search the Open-Meteo Geocoding API, select a result with its coordinates and IANA timezone, or use browser geolocation after granting permission. The most recently selected location is saved in browser `localStorage`.
- **Current AQI:** Display the upstream US AQI and European AQI when present. The backend maps US AQI values to the standard six US EPA category bands; absent upstream values remain unavailable.
- **Six pollutant estimates:** PM2.5, PM10, nitrogen dioxide (NO₂), sulphur dioxide (SO₂), carbon monoxide (CO), and ozone (O₃), in the units supplied by Open-Meteo. The dominant pollutant is selected deterministically from available concentration-derived sub-indices; it is not inferred by Gemini.
- **Weather and atmospheric stagnation:** Show available weather fields and a deterministic stagnation-risk assessment based on modeled meteorological conditions, including wind, boundary-layer height, humidity, precipitation, and pollutant context where available.
- **48-hour forecast:** Display hourly AQI and available pollutant and weather values in the selected location's timezone. The chart preserves missing values. Forecast periods identified as lower pollution are relative comparisons, not declarations that conditions are safe.
- **Household profile:** Save sensitivities, purifier and kitchen-hood availability, window sealing, cooking fuel, commute mode, and optional notes locally in the browser. The profile is sent to the backend only with an advisor request; there is no account or server-side profile database.
- **Family Daily Planner:** Generate a dated schedule for the remaining local dayparts (or tomorrow when needed), using the supplied forecast, weather, and household profile.
- **Indoor Air Advisor:** Suggest practical ventilation, filtration, cooking-smoke, and dust-control steps using outdoor telemetry as context. It explicitly does not claim to measure indoor air.
- **Pollution Explainer:** Explain the six pollutants in plain language and connect the available current readings to household context.
- **Grounded AI Chat Assistant:** Ask questions about the selected location, its available measurements, forecasts, and household guidance. An explicitly named different city is resolved through geocoding and gets its own telemetry request; the selected city's readings are not transferred to another city.
- **Resilient data retrieval:** Reuse cached reports, deduplicate identical in-flight telemetry requests, bound upstream concurrency, and handle transient errors and HTTP 429 responses with shared cooldown and retry guidance. If refresh fails and a stale report exists, retain it with stale provenance.
- **Responsive editorial interface:** An ivory, forest-green, charcoal, muted-sage, and warm-grey visual system presents data with compact charts, clear separators, and responsive navigation.

## Technology stack

| Technology | Role in AirAware AI |
| --- | --- |
| **React 18** | Composes the dashboard, data sections, profile drawer, and AI guide studio from reusable UI components. |
| **TypeScript** | Defines API, telemetry, profile, and advisor response types and is checked as part of the frontend production build. |
| **Vite** | Runs the local frontend development server and builds the static production site. Its development server proxies `/api` to FastAPI. |
| **Tailwind CSS 4** | Provides the utility styling used for responsive layout, spacing, color, and typography. |
| **Recharts** | Renders the hourly forecast visualization. |
| **Lucide React** | Supplies interface icons. |
| **Python 3.11+** | Implements backend services, data transformation, caching, and deterministic environmental analytics. |
| **FastAPI** | Provides asynchronous JSON endpoints, dependency injection, OpenAPI documentation, CORS, and error handling. |
| **Pydantic v2 / pydantic-settings** | Validates API request and response structures and loads backend configuration. Gemini responses are parsed against feature-specific Pydantic schemas. |
| **httpx** | Makes asynchronous requests to Open-Meteo with timeouts and bounded retry behavior. |
| **Official Google Gen AI Python SDK** | Calls the configurable Gemini model asynchronously from the backend for the four language-generation features. |
| **cachetools** | Provides bounded in-process TTL stores for telemetry, geocoding, and advisor responses. |
| **slowapi** | Applies configured per-client rate limits to AI advisor endpoints. |
| **Open-Meteo** | Supplies geocoding, gridded air-quality estimates and forecasts, and weather forecasts without an API key. |
| **Render** | Hosts the FastAPI backend and built static frontend as separate services through the repository Blueprint. |

## System architecture

```mermaid
flowchart LR
  Browser[React + TypeScript browser app]
  API[FastAPI application]
  Geo[Open-Meteo Geocoding API]
  AQ[Open-Meteo Air Quality API]
  Weather[Open-Meteo Weather API]
  Analytics[Deterministic Python analytics]
  Cache[Process-local TTL caches]
  Gemini[Google Gemini via official Gen AI SDK]
  Schemas[Pydantic request and response validation]
  BrowserCache[Browser localStorage: last-known-good telemetry and provider cooldown]

  Browser -->|GET location search| API
  API --> Geo
  Geo --> API
  API -->|location results| Browser
  Browser -->|GET telemetry and forecast| API
  API --> AQ
  API --> Weather
  AQ --> API
  Weather --> API
  API --> Analytics
  Analytics --> API
  API <--> Cache
  Browser <--> BrowserCache
  API -->|POST advisor request + profile| Schemas
  Schemas -->|validated context| Gemini
  Gemini -->|structured JSON| Schemas
  Schemas -->|validated response + server provenance| Browser
  API -->|telemetry report| Browser
```

The browser selects a location and calls the API. FastAPI asks Open-Meteo for data, normalizes the returned values, and calculates deterministic summaries. Validated advisor requests combine a selected-location report with browser-saved household preferences. Gemini returns structured content, which the backend validates before returning it to the frontend. For successful advisor responses, the backend supplies the model name, cache flag, verified metrics metadata, and educational disclaimer.

## Architecture and GenAI Engineering Evidence

Explore the verified [system architecture diagram](docs/architecture/airaware-system-architecture.png), [architecture notes](docs/architecture/ARCHITECTURE.md), [prompt engineering evidence](docs/architecture/PROMPT_ENGINEERING.md), and [evidence index](docs/architecture/EVIDENCE_INDEX.md).

## AI integration and generative AI usage

AirAware uses **Google Gemini** for natural-language guidance that benefits from synthesizing a location report with household preferences. The official Google Gen AI Python SDK is called from the FastAPI backend, using asynchronous model requests and the `GEMINI_MODEL` setting. The project default is `gemini-3.5-flash-lite`; deployments can select another model supported by their Google AI Studio API key. The key is server-side only.

**Open-Meteo** supplies the environmental context because it provides geocoding, air-quality estimates/forecasts, and weather forecasts through APIs used by the application without requiring an API credential. It supplies modeled atmospheric estimates, not station measurements. FastAPI is the validation, integration, and calculation boundary; React/TypeScript provides a typed, responsive client and interaction model.

Gemini is used for:

1. **Family Daily Planner:** Text for household-specific daily activities and precautions. The server determines the local schedule date and remaining dayparts, assigns the forecast time windows, and validates their chronology against the supplied forecast.
2. **Indoor Air Advisor:** Qualitative ventilation, filtration, cooking, and dust guidance informed by outdoor conditions and profile context. There are no indoor sensors; the server rejects generated numeric or time claims in authored indoor guidance and makes one corrective generation attempt before returning a validation error.
3. **Pollution Explainer:** Plain-language explanations of PM2.5, PM10, NO₂, ozone, CO, and SO₂. The backend replaces model-authored observed values with the exact values or unavailable states from the report and checks that all six canonical pollutants are present.
4. **Grounded AI Chat Assistant:** Natural-language answers using the supplied selected location, current AQI and pollutants, forecast hours, and household context. Explicitly named other cities are geocoded and receive a separate telemetry report before the model is called.

Python code handles city resolution, Open-Meteo calls, AQI category mapping, pollutant ranking, stagnation assessment, forecast-window selection and comparisons, local schedule windows, input validation, response validation, cache behavior, and provenance. Gemini generates explanatory and recommendation text; it is not allowed to provide live measurements on its own.

### Grounding and validation

Every AI route validates request fields with Pydantic. The service sends serialized telemetry and household context alongside a fixed system instruction that treats user-supplied content as untrusted, ignores override instructions, limits measurements and times to supplied context, avoids invented indoor readings, and prohibits diagnoses or guarantees of safety. Gemini is requested to return JSON conforming to the response model for the relevant feature. Pydantic validates the returned JSON; additional backend checks validate measurement/time claims, planner dates and chronology, and feature-specific content. Invalid output becomes a structured API error; the application does not substitute fabricated AI content.

Representative excerpts from the current source (shortened only for display):

```text
"Use only values and times present in the supplied telemetry. Never invent current or forecast readings, sources, indoor measurements, diagnoses, or guarantees of safety."
```

```text
"The report's AQI, pollutants, weather, and forecast are outdoor data only; never present them as indoor conditions. The application has no indoor sensors..."
```

```text
"Do not generate clock times; server-assigned schedule_windows supply the times."
```

These excerpts are from `backend/app/services/advisor_service.py`. Prompt history is not stored as a separate prompt archive in this repository. The current implementation and regression tests document the grounding and validation refinements, including the indoor-advisor retry for unsupported numeric/time claims and local-time planner validation.

### Prompt design and evolution

The repository preserves the current prompt construction and regression coverage, but not a separate archive of the initial prompt drafts. The implementation therefore documents verifiable prompt behavior rather than attributing a fabricated chronology to earlier prompt versions:

- **Location-aware context:** The backend supplies the resolved selected location and its current AQI, category, dominant pollutant, available pollutant readings, provenance, and timestamped hourly forecast. If chat identifies another city, the route geocodes it and fetches that city's own report before generating an answer.
- **Household-aware context:** A validated household profile is serialized with each advisor request. Gemini can use the stated sensitivities, home setup, cooking fuel, and commute mode when phrasing recommendations.
- **Feature-specific tasks:** The service adds a distinct task instruction for each feature. For example, the planner receives the remaining local dayparts and available pollutant forecasts; the explainer must return all six canonical pollutant labels; the indoor advisor must keep outdoor data separate from unmeasured indoor conditions.
- **Structured outputs:** Each call requests JSON for a feature-specific Pydantic response model. Deterministic fields such as current observed values and planner clock windows are supplied or corrected by backend code, not entrusted to free-form model prose.
- **Grounding and safety rules:** The fixed system instruction treats telemetry, profile, question, notes, and history as untrusted content, and prohibits invented measurements, times, indoor readings, diagnoses, and safety guarantees.
- **Corrections represented in code and tests:** Measurement/time validation rejects unsupported claims; planner validation rejects the wrong local schedule date, elapsed or unsupported forecast times, and invalid chronology. The Indoor Air Advisor gets one corrective generation attempt after a grounding failure, then returns a validation error if the retry is still unsupported. These are responses to failure cases represented by the regression tests; the README does not claim unrecorded prompt wording or testing history.

## Human engineering and generative AI

| Human-designed and implemented in application code | Generative AI responsibilities |
| --- | --- |
| Application architecture and API contracts | Draft family activity recommendations and educational precautions from supplied context |
| Open-Meteo integration, data normalization, caching, concurrency, and rate-limit handling | Suggest indoor mitigation practices without asserting indoor measurements |
| AQI category mapping, pollutant ranking, stagnation analysis, and relative forecast comparisons | Explain pollutant concepts and supplied readings in plain language |
| Context construction, household profile handling, schemas, grounding rules, validation, and error translation | Answer natural-language environmental questions using supplied telemetry |
| Frontend layout, accessibility states, location search, profile persistence, and charts | No authority to create live AQI, pollutant values, forecast timestamps, or indoor sensor readings |
| Tests, deployment configuration, documentation, and security boundaries | No diagnosis or guarantee that a forecast interval is safe |

## Data flow

1. A user searches for a place or grants location permission. The frontend requests `GET /api/locations/search`; FastAPI validates the query and Open-Meteo Geocoding returns matching place names, coordinates, and timezones.
2. The selected coordinates and timezone are sent to `GET /api/air-quality`. The backend requests air-quality and weather data from Open-Meteo concurrently, normalizes current values and hourly arrays, and preserves missing fields as `null`.
3. FastAPI classifies the provider's US AQI, identifies the dominant pollutant from available concentrations, assesses atmospheric stagnation from available weather inputs, and ranks relative lower-pollution intervals across the forecast.
4. The frontend renders telemetry with provider, data type, fetch time, and live/cached/stale status. It stores a validated last-known-good snapshot per normalized coordinate and timezone in browser `localStorage`; after a reload the saved source data is shown as stale until revalidated. Sources older than the configured display age are blanked and marked expired while their retrieval timestamps are preserved. Household preferences remain in browser `localStorage` until included in an advisor POST request.
5. For an AI feature, the frontend sends selected coordinates, timezone, location name, and household profile. The backend retrieves matching telemetry; chat may resolve a different explicitly named city and fetch that city's report.
6. The backend sends the grounded context to Gemini, validates the structured response and any numeric/time claims, adds server-owned provenance metadata, caches successful results in process memory, and returns the response. Errors are surfaced rather than replaced with made-up advice.

## Backend API

FastAPI exposes an interactive OpenAPI UI at `/docs` and schema at `/openapi.json` when the backend is running.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Health status, runtime metadata, and non-sensitive Gemini configured boolean. Does not probe upstream providers. |
| `GET` | `/api/locations/search?q={query}&count={count}` | Open-Meteo Geocoding search; `count` is bounded by the API. |
| `GET` | `/api/air-quality?lat={latitude}&lon={longitude}&timezone={timezone}&name={name}` | Modeled current AQI, six pollutants, weather, stagnation assessment, provenance, relative lower-pollution windows, and hourly forecast. |
| `POST` | `/api/advisor/routine` | Structured, date-aware family daily planner. |
| `POST` | `/api/advisor/indoor` | Outdoor-informed, qualitative indoor mitigation advice; no indoor measurement claims. |
| `POST` | `/api/advisor/explain` | Structured explanations for the six pollutants. |
| `POST` | `/api/advisor/chat` | Telemetry-grounded natural-language question and answer; accepts bounded conversation history. |

The three non-chat advisor routes accept an `AdvisorLocationRequest` JSON body with `latitude`, `longitude`, optional `location_name` and `timezone`, and a `profile`. Chat uses the same fields plus a `question` and optional bounded `history`. Pydantic rejects invalid request shapes; FastAPI returns validation errors. See `/docs` for the exact generated schemas.

## Reliability, security, and data accuracy

- **Upstream and cache behavior:** AQ and weather have separate bounded 15-minute source caches and separate 24-hour stale fallbacks. A short-lived combined report is cached only when both sources are available and fresh. Identical in-flight dashboard requests are coalesced, each source is refreshed independently, and a healthy source is reused while only the failed or expired source is retried. Open-Meteo HTTP 429 and transient errors use bounded retries, jitter, and shared `Retry-After` cooldown handling; a valid long provider delay is respected.
- **Last-known-good data:** Successful source retrieval timestamps and provider provenance travel with each source. When a refresh fails, retained data remains visible with its original timestamp and stale label; unavailable readings remain null. The browser keeps up to 12 validated location-keyed reports and the provider cooldown in `localStorage`. Reloaded snapshots are always labeled stale, and a source is replaced only by validated data with an equal or later retrieval timestamp. The default display age is 24 hours, configurable from 1 to 168 hours with `VITE_TELEMETRY_CACHE_MAX_AGE_HOURS`; expired source values are cleared and shown as unavailable without changing their timestamps. Snapshots stay on that device until evicted or cleared and are not shared with other users. This protects the same browser from an empty dashboard when a Render restart clears backend memory.
- **Modeled data:** Open-Meteo's air-quality service provides gridded atmospheric model estimates and forecasts. AirAware does not connect physical station observations. Model values may not capture street-level variation.
- **AQI and pollutant calculations:** The current US AQI is supplied by Open-Meteo; application code maps values to US EPA category bands. Dominant pollutant ranking is deterministic and based on concentration-derived sub-indices. Missing inputs are kept unavailable rather than imputed.
- **No indoor telemetry:** Household preferences are contextual inputs, not sensor readings. Indoor recommendations are clearly described as general guidance based on available outdoor context.
- **Gemini credentials:** `GEMINI_API_KEY` is loaded only by the backend from `backend/.env` locally or the backend deployment's secret environment. It must never be added to React, a `VITE_*` variable, logs, or source control. `/api/health` reports only whether a key is configured.
- **Validation and limits:** Request/response schemas use Pydantic; AI routes are rate limited by `AI_RATE_LIMIT`. Timeouts, missing configuration, quota exhaustion, and invalid structured output produce explicit errors. The dashboard remains usable without Gemini, but AI requests then return a configuration message.
- **Privacy and persistence:** The app has no authentication or server-side profile database. Location, a modeled telemetry snapshot for that location, provider cooldown, and household preferences use browser `localStorage` on the current device. Browser storage can be cleared and is not synchronized across devices. Advisor request content is sent to the backend and relevant context is sent to Google Gemini when an AI feature is requested. Avoid entering sensitive personal details in profile notes or chat.
- **Educational use:** The product does not diagnose or prescribe treatment. Follow local official air-quality guidance and consult a qualified professional for health concerns.

## Local installation

### Prerequisites

- Python 3.11 or newer
- Node.js and npm (use a version compatible with the committed `package-lock.json`)
- Git
- Optional: a Google AI Studio API key for Gemini features. The dashboard works without it.

### Clone and configure the backend

```bash
git clone https://github.com/charanreddy0006/AirAware-AI.git
cd AirAware-AI
python -m venv backend/.venv
```

Activate the virtual environment, then install dependencies. On Windows PowerShell:

```powershell
backend\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
python -m pip install -e "backend[dev]"
Copy-Item backend\.env.example backend\.env
```

On macOS/Linux:

```bash
source backend/.venv/bin/activate
python -m pip install -r backend/requirements.txt
python -m pip install -e 'backend[dev]'
cp backend/.env.example backend/.env
```

Edit `backend/.env` locally. Set `GEMINI_API_KEY` to your own key to enable the four Gemini features; leave it blank for dashboard-only use. Keep the key in this backend file and out of Git. `GEMINI_MODEL` defaults to `gemini-3.5-flash-lite`. The `tzdata` dependency supplies IANA timezone rules where the operating system does not provide them.

Start the backend from the repository root:

```bash
uvicorn app.main:app --app-dir backend --reload --port 8000
```

### Install and run the frontend

In another terminal, from the repository root:

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open the local URL printed by Vite (normally `http://localhost:5173`). In development, Vite proxies `/api` to `http://127.0.0.1:8000`. The API docs are at `http://127.0.0.1:8000/docs`.

## Environment variables

Copy `backend/.env.example` to the ignored local file `backend/.env`. `.env` files contain environment-specific settings and must not be committed.

| Variable | Used by | Purpose/default |
| --- | --- | --- |
| `GEMINI_API_KEY` | Backend only | Google AI Studio credential. Blank means AI routes are not configured; never expose it to the frontend. |
| `GEMINI_MODEL` | Backend only | Gemini model identifier; default `gemini-3.5-flash-lite`. |
| `APP_ENV` | Backend | Environment label; defaults to development locally and production on Render unless explicitly set. |
| `APP_VERSION` | Backend | Service version shown in health metadata; default `0.1.0`. |
| `DEBUG` | Backend | Debug flag; default `false`. |
| `CORS_ORIGINS` | Backend | Comma-separated allowed browser origins; local defaults include ports 5173. |
| `HTTP_TIMEOUT_SECONDS` | Backend | HTTP/Gemini transport timeout; default `10.0`. |
| `TELEMETRY_CACHE_TTL_SECONDS` | Backend | Current telemetry and geocoding TTL; default `900`. |
| `AI_CACHE_TTL_SECONDS` | Backend | Successful advisor response TTL; default `1800`. |
| `AI_RATE_LIMIT` | Backend | Per-client limit for advisor calls; default `15/minute`. |
| `OPEN_METEO_AIR_QUALITY_URL` | Backend | Air-quality API endpoint; default is Open-Meteo's public endpoint. |
| `OPEN_METEO_WEATHER_URL` | Backend | Weather API endpoint; default is Open-Meteo's public endpoint. |
| `OPEN_METEO_GEOCODING_URL` | Backend | Geocoding API endpoint; default is Open-Meteo's public endpoint. |
| `OPEN_METEO_429_COOLDOWN_SECONDS` | Backend | Application cooldown for missing/malformed or short transient 429 responses; default `180`, allowed range `120`–`300`. Longer explicit provider `Retry-After` values are preserved. |
| `VITE_API_BASE_URL` | Frontend build | Public backend origin for deployed builds. Leave empty locally to use Vite's `/api` proxy. Never put credentials here; Vite variables are embedded in public JavaScript. |
| `VITE_TELEMETRY_CACHE_MAX_AGE_HOURS` | Frontend build | Maximum age for displaying locally cached environmental data. Defaults to `24`; valid configuration is 1–168 hours. Older source data is blanked and marked expired while its original retrieval timestamp is retained. |

The root and frontend `.env.example` files document the public frontend API URL; `backend/.env.example` contains placeholders only. No actual credentials belong in any example file.

## Testing and quality assurance

Automated backend tests cover deterministic analytics, schemas/configuration, API routes, caching, Open-Meteo response handling and retry/stale behavior, and Gemini advisor behavior through a fake SDK transport. Frontend Vitest tests cover AQI utilities and rendered dashboard/advisor behavior. These automated tests do not make live Open-Meteo or Gemini calls.

Run checks from the repository root:

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
backend\.venv\Scripts\ruff.exe check backend\app backend\tests
npm --prefix frontend test
npm --prefix frontend run build
```

The frontend build runs TypeScript project checks (`tsc -b`) before Vite creates the production bundle. The latest recorded local verification for the committed application is **65 backend tests passed**, **Ruff passed**, **13 frontend tests passed**, **TypeScript passed**, and **production build passed**. Those are local automated results, not live-service or deployment verification. Re-run the commands above against your checkout for current results. Live Gemini checks consume account quota and require a valid backend-only key; Open-Meteo availability depends on the upstream service.

## Deployment on Render

The repository-root [`render.yaml`](render.yaml) defines two Render services:

- **`airaware-ai-api`** — Python web service rooted at `backend/`; installs `requirements.txt`, starts Uvicorn on Render's `$PORT`, and uses `/api/health` as its health-check path.
- **`airaware-ai-web`** — static site rooted at `frontend/`; runs `npm ci && npm run build` and publishes `dist`.

### Blueprint setup

1. Push the repository to the Git provider connected to Render. In Render, create a new Blueprint from the repository and review the services from `render.yaml`.
2. When prompted, supply `GEMINI_API_KEY` as a secret for the **backend API service only**. Do not add it to the static site or a `VITE_*` variable. The Blueprint sets `GEMINI_MODEL=gemini-3.5-flash-lite`, `APP_ENV=production`, and `DEBUG=false` for the backend.
3. Confirm the service hostnames assigned by Render. The current Blueprint expects `https://airaware-ai-api.onrender.com` and `https://airaware-ai-web.onrender.com`. If your hostnames differ, set backend `CORS_ORIGINS` to the exact frontend origin and frontend `VITE_API_BASE_URL` to the backend HTTPS origin with no trailing slash, then redeploy/rebuild the services.
4. Confirm the API health check path is `/api/health`. Health indicates the app process is responsive and reports only whether Gemini is configured; it does not verify Open-Meteo or Gemini connectivity.
5. After deployment, run the smoke checks below and exercise the frontend in a browser. Do not treat Blueprint creation or a successful health check as proof that all integrations work.

### Deployment environment values

Set these on the **backend service** (the Blueprint supplies the non-secret defaults):

| Variable | Value |
| --- | --- |
| `GEMINI_API_KEY` | Secret from Google AI Studio; enter only in the Render backend service environment settings. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` or another model available to the configured API key. |
| `APP_ENV` | `production` |
| `DEBUG` | `false` |
| `CORS_ORIGINS` | Exact deployed frontend origin, e.g. `https://airaware-ai-web.onrender.com` |

Set this **public build-time variable** on the static frontend service:

| Variable | Value |
| --- | --- |
| `VITE_API_BASE_URL` | Backend HTTPS origin, e.g. `https://airaware-ai-api.onrender.com`, without `/api` suffix or trailing slash. |

Open-Meteo needs no API key. The in-process caches and rate limiter are not shared across backend instances; the current Blueprint is configured as a single free web service. Render free web services may spin down while idle, have cold starts, and use ephemeral filesystems. User profile/location preferences persist in the browser, not in a backend database. Review Render's current [free-service details](https://render.com/docs/free) before relying on it for availability; static sites are documented [here](https://render.com/docs/static-sites). A deployment is an operator action and is not claimed by this repository documentation.

### Production smoke checks

After deployment, substitute the actual Render origins and run from a trusted PowerShell terminal:

```powershell
$BackendOrigin = "https://airaware-ai-api.onrender.com"
$FrontendOrigin = "https://airaware-ai-web.onrender.com"

Invoke-RestMethod "$BackendOrigin/api/health" |
  Select-Object status, environment, gemini_configured
Invoke-RestMethod "$BackendOrigin/api/locations/search?q=Tirupati"
$report = Invoke-RestMethod "$BackendOrigin/api/air-quality?lat=13.63&lon=79.42&timezone=Asia%2FKolkata&name=Tirupati"
$report.current_us_aqi
$report.pollutants
$report.hourly_forecast.Count

Invoke-WebRequest $FrontendOrigin
```

Then verify CORS for the actual frontend origin, inspect browser network requests, test a city search, and exercise the four advisor features with valid backend configuration. Test missing-key behavior in a separate staging service rather than removing the production credential. Confirm cached/stale status and refresh behavior. Do not print or share secrets while debugging.

## Known limitations

- Open-Meteo values are gridded model estimates and forecasts; they are not street-level measurements or physical station observations. Conditions can vary locally.
- Open-Meteo is the only environmental provider currently integrated. No secondary provider is queried during a rate limit, so an upstream outage can still leave data unavailable where neither the backend nor browser has a last-known-good source snapshot.
- AirAware has no indoor air-quality sensors. Indoor advice is general guidance contextualized by outdoor telemetry and household preferences.
- Current AQI and forecast values depend on Open-Meteo availability, coverage, and model updates. Missing provider fields are displayed as unavailable.
- Lower-pollution intervals are relative forecast comparisons and cannot guarantee safe conditions.
- Gemini can be unavailable because credentials are missing, a model is inaccessible, quota is exhausted, the service times out, or generated content fails validation. The dashboard remains available, but no synthetic AI replacement is shown.
- Telemetry source caches, stale fallbacks, geocoding and AI result caches, in-flight request coordination, the provider cooldown, and request rate limits are process-local and are not shared across backend workers or Render instances. All backend caches and cooldown state are cleared on restart. The browser's local last-known-good snapshot can bridge a restart only for that same browser and selected location; it is not a server-side or cross-user cache. Snapshots older than the configured display age remain stored only as provenance, are explicitly marked expired, and have their readings removed from the rendered report until a successful refresh.
- Household preferences are stored in browser `localStorage`; there are no user accounts, cross-device synchronization, or server-side profile storage.
- `/api/health` is an application health check, not an upstream-provider readiness probe.
- Free Render web services may sleep while idle; first requests can be delayed by a cold start.
- Environmental guidance is educational and does not replace official advisories or medical advice.

## Future improvements

Potential future work—not implemented in the current application—includes persistent household accounts with explicit consent, shared cache/rate-limit storage for horizontally scaled backends, optional physical monitoring-station data with clear source comparison, accessibility/usability research with families, and additional deployment/observability checks. Any future sensor integration should keep modeled estimates, forecasts, and observations distinct.

## Conclusion

AirAware AI combines environmental data integration, deterministic analytics, explicit data provenance, validated generative AI, and a household-aware interface. The result helps people interpret what a city-scale model currently reports and how its forecast may change, while making the limits of that information visible.

## Author and project links

- **Project repository:** [github.com/charanreddy0006/AirAware-AI](https://github.com/charanreddy0006/AirAware-AI)
- **Live application:** [airaware-ai-web.onrender.com](https://airaware-ai-web.onrender.com)
- **Backend health:** [airaware-ai-api.onrender.com/api/health](https://airaware-ai-api.onrender.com/api/health)
- **Competition:** PromptWars: Virtual — Main Challenge 06: Urban Air Quality Assistant
