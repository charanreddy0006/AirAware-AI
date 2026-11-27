# AirAware AI — Implementation Plan

**Project:** AirAware AI (PromptWars Virtual Challenge 06)
**Domain:** Intelligent Urban Air Quality Assistant for Severe Winter Smog
**Cost Constraint:** Free & open-source services only; Google AI Studio free tier (`GEMINI_API_KEY`); zero Google Cloud credits.

**Current delivery status:** Phases 1–3, Phase 3.1, Gemini advisor features, and the final functional quality improvements below are implemented. Test results are reported per verification run; deployment remains an operator action and no live service deployment is implied.

---

## Approved Technical Decisions

1. **Frontend:** React + TypeScript + Vite + Tailwind CSS (+ Recharts & Lucide React).
2. **Backend:** Python (3.11+) + FastAPI + Pydantic v2 + `httpx` + `cachetools` + `slowapi`.
3. **Generative AI:** Official `google-genai` Python SDK (`GEMINI_API_KEY` kept strictly server-side).
4. **Telemetry & Geocoding:** Open-Meteo Air Quality API, Open-Meteo Weather Forecast API, and Open-Meteo Geocoding API (no API keys required).
5. **Client Preferences:** `localStorage` for household sensitivities and home setup initially.
6. **Deferred (Modular Extension Points Preserved):** PostgreSQL, OpenAQ physical station feeds, and Docker Compose.
7. **Data Integrity & Transparency:**
   - Never fabricate AQI or pollutant numbers.
   - Explicitly distinguish **modeled/assimilated current estimates**, **hourly forecasts**, and **physical monitoring-station observations** (Open-Meteo provides modeled/assimilated reanalysis & forecasts; station observations are clearly marked as not yet connected while OpenAQ is deferred).
   - Handle `null`/unavailable upstream values honestly in API payloads and UI.
   - Compute AQI categories, winter inversion risk, and clean-air windows deterministically before calling Gemini.
   - Include clear health disclaimers and avoid medical diagnoses.

---

## Target Repository Structure

```text
AirAware-AI/
├── .gitignore
├── .env.example
├── README.md
├── docs/
│   ├── implementation-plan.md
│   └── architecture.md
├── backend/
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   └── exceptions.py
│   │   ├── schemas/
│   │   │   ├── common.py
│   │   │   ├── air_quality.py
│   │   │   ├── profile.py
│   │   │   └── ai.py
│   │   ├── clients/
│   │   │   ├── open_meteo.py
│   │   │   └── gemini_client.py
│   │   ├── services/
│   │   │   ├── air_quality_service.py
│   │   │   ├── cache_service.py
│   │   │   └── advisor_service.py
│   │   └── api/
│   │       └── routes/
│   │           ├── health.py
│   │           ├── locations.py
│   │           ├── air_quality.py
│   │           └── advisor.py
│   └── tests/
│       ├── test_health.py
│       ├── test_air_quality_service.py
│       ├── test_advisor_service.py
│       └── test_routes.py
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── index.css
        ├── types/
        ├── api/
        ├── hooks/
        ├── components/
        └── tests/
```

---

## Phased Execution Roadmap

### Phase 1: Project Structure & Backend Foundation
- Initialize `.gitignore`, `.env.example`, `docs/implementation-plan.md`, and complete `backend/` + `frontend/` scaffold.
- Set up FastAPI app factory, Pydantic `BaseSettings` configuration, structured exception handlers, CORS, and `GET /api/health`.
- Create modular schema definitions (`common.py`, `air_quality.py`, `profile.py`, `ai.py`) and stub/interface boundaries for future PostgreSQL/OpenAQ extensions.
- Verify backend virtual environment, dependency installation, and passing `pytest` + live `/api/health` smoke check.
- Scaffold minimal runnable React + TypeScript + Vite + Tailwind CSS frontend (`npm run build` / `tsc --noEmit` verified).

### Phase 2: Open-Meteo Integration & Tested Data Processing
- Implement async `OpenMeteoClient` (`geocoding-api.open-meteo.com`, `air-quality-api.open-meteo.com`, `api.open-meteo.com`).
- Implement deterministic US EPA AQI categorization, dominant pollutant identification, winter atmospheric inversion risk scoring (wind speed, boundary layer height, humidity, PM2.5/NO2), and cleanest outdoor window detection over 48-hour forecasts.
- Add explicit `DataProvenance` metadata (`data_kind`: `"modeled_estimate"` | `"forecast"` | `"station_observation"`, source attribution, coordinates, timestamps).
- Expose `GET /api/locations/search` and `GET /api/air-quality`.
- Write and pass unit tests + `respx` mocked integration tests covering normal, partial-null, and upstream-error cases.

### Phase 3: React Dashboard & Live API Connection
- Build typed frontend API client & custom hooks with Vite `/api` proxy.
- Build Location Search bar + geolocation trigger, Household Profile drawer (`localStorage`), Data Provenance & Health Disclaimer banners.
- Build Environmental Intelligence Dashboard: Hero AQI gauge, Pollutant concentration grid (handling `null` honestly), Winter Inversion & Dispersion panel, and 48h Forecast & Clean-Air Windows chart (Recharts).
- Verify live end-to-end integration against running FastAPI + Open-Meteo.

### Phase 4: Gemini AI Assistant & Structured Responses
- Implement `GeminiClient` using official `google-genai` SDK (`GEMINI_API_KEY` server-side only), with structured JSON schema support, TTL caching, and `429`/timeout resilience.
- Build `AdvisorService` with strict telemetry-grounding system prompts (never invent numbers, never diagnose).
- Expose `POST /api/advisor/explain` and `POST /api/advisor/chat` + frontend Pollution Impact Explainer & Grounded Smog Q&A Assistant.
- Write backend unit/mock tests and frontend tests.

### Phase 5: Daily Routines & Indoor Air-Quality Advisor
- Expose `POST /api/advisor/routine` and `POST /api/advisor/indoor` combining deterministic clean-air windows + household profile + Gemini structured outputs.
- Build Frontend Low-Emission Daily Routine Planner (time-blocked schedule) and Indoor Air Quality Improvement Advisor ("Open Windows vs. Seal & Filter" decision + prioritized checklist).
- Verify with automated tests and live UI checks.

### Phase 6: Testing, Responsive Design & Error Handling
- Polish responsive mobile/tablet/desktop layout, accessibility, loading skeletons, and honest degraded/offline/429 error states.
- Add `slowapi` rate limiting on AI endpoints and strict input sanitization.
- Run complete backend (`pytest`) and frontend (`tsc --noEmit`, `vitest`, `vite build`) test suites.

### Phase 7: Deployment, README & Demonstration Readiness
- Write comprehensive `README.md` (architecture, API attribution, local setup, free-tier deployment steps for Render/Railway + Vercel/Netlify/Cloudflare Pages) and `docs/architecture.md`.
- Perform final end-to-end verification across backend tests, frontend tests, production build, and live server health/smoke checks.
- Render API and static-site configuration is prepared in `render.yaml`; production deployment, hostname/CORS confirmation, and live URL verification remain operator actions and are not claimed complete.

### Final functional quality improvements
- Ground chat in an explicit selected-location block, current AQI/pollutants, and timestamped forecast context. If the question names another city, geocode it and retrieve its own telemetry; report an understandable error if it cannot be resolved. Keep strict number/time validation in place.
- Build family plans against selected-location local time. Include the schedule date, omit elapsed dayparts, use only supplied forecast ranges for the target date, and validate chronology. When the remaining day is over, target the next day's forecast.
- Rank lower-pollution windows using relative AQI plus available pollutant forecasts (PM2.5, PM10, NO2, ozone), and show which forecast comparisons contributed. These periods are never represented as guaranteed safe.
- Keep the header's full navigation at wide desktop sizes and provide a compact toggle menu with a separate search row at smaller widths.
- Keep all four Gemini features educational and telemetry-grounded. Outdoor model data is not indoor measurement; Open-Meteo station observations are not connected.
- Required setup: `backend/.env` with server-side Gemini settings; install `backend/requirements.txt` (including IANA `tzdata` for Windows local-time planning); install frontend packages from `frontend/package-lock.json`.
