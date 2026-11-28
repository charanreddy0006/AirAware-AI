import { useEffect, useRef, useState } from "react";
import { ArrowRight, LoaderCircle, Send } from "lucide-react";
import {
  ApiClientError,
  requestAdvisorChat,
  requestDailyRoutine,
  requestIndoorGuide,
  requestPollutionExplanation,
} from "../api/client";
import type { AirQualityReport, HouseholdProfile, LocationResult } from "../types/airQuality";
import type { AdvisorTelemetryProvenance, ChatResponse, ChatTurn, ExplanationResponse, IndoorResponse, RoutineResponse } from "../types/advisor";
import { advisorRequest } from "../types/advisor";

type Feature = "routine" | "indoor" | "explain" | "chat";
const VENTILATION_LABELS = {
  seal_and_filter: "Keep windows closed and filter",
  brief_cross_ventilation: "Brief cross-ventilation",
  relative_lower_pollution_window: "Consider brief ventilation during a relative forecast improvement",
  data_unavailable: "Ventilation timing unavailable",
} as const;

const FEATURES: { id: Feature; number: string; title: string; eyebrow: string; action: string }[] = [
  { id: "routine", number: "01", title: "A day with the air in mind", eyebrow: "Family daily planner", action: "Build today's plan" },
  { id: "indoor", number: "02", title: "Make home a calmer refuge", eyebrow: "Indoor air advisor", action: "Review home guidance" },
  { id: "explain", number: "03", title: "Read what is in the air", eyebrow: "Pollution explainer", action: "Explain today's mix" },
  { id: "chat", number: "04", title: "Ask a grounded question", eyebrow: "Air quality assistant", action: "Ask AirAware" },
];

interface AdvisorStudioProps {
  location: LocationResult;
  profile: HouseholdProfile;
  report: AirQualityReport;
}

function ErrorMessage({ message, onRetry }: { message: string; onRetry: () => void }) {
  const notConfigured = message.toLowerCase().includes("gemini_api_key") || message.toLowerCase().includes("not configured");
  return (
    <div className="my-5 border-l-2 border-[#9A3B26] bg-[#F3ECE0] px-4 py-3 text-sm text-[#292D29]" role="alert">
      <p className="font-medium">{notConfigured ? "AI features need server configuration" : "We could not complete this request"}</p>
      <p className="mt-1 text-xs leading-relaxed">{notConfigured ? "Add GEMINI_API_KEY to backend/.env, restart the backend, and try again. The air-quality dashboard remains available without it." : message}</p>
      <button type="button" onClick={onRetry} className="mt-2 text-xs font-semibold text-[#315B46] underline underline-offset-2">Retry</button>
    </div>
  );
}

function TelemetryMeta({ provenance }: { provenance?: AdvisorTelemetryProvenance | null }) {
  if (!provenance) return null;
  const sourceState = (item: AdvisorTelemetryProvenance["current"] | null, label: string) => {
    if (!item) return `${label}: unavailable`;
    if (item.is_expired) {
      const timestamp = item.fetched_at ? `, expired (last retrieved ${new Date(item.fetched_at).toLocaleString()})` : ", expired";
      return `${label}: unavailable${timestamp}`;
    }
    if (item.is_available === false) return `${label}: unavailable`;
    const status = item.is_stale ? "stale cached" : item.is_cached ? "cached" : "retrieved";
    const timestamp = item.fetched_at ? `, last successful retrieval ${new Date(item.fetched_at).toLocaleString()}` : "";
    return `${label}: ${status}${timestamp}`;
  };
  return <p className="mt-1 text-[10px] leading-4 text-[#777A70]">Telemetry used — {sourceState(provenance.current, "AQ")} · {sourceState(provenance.forecast, "forecast")} · {sourceState(provenance.weather, "weather")}</p>;
}

function ResultMeta({ model, cached, provenance }: { model: string; cached: boolean; provenance?: AdvisorTelemetryProvenance | null }) {
  return <div className="mt-5 border-t border-[#E8E6DF] pt-3 text-[11px] text-[#777A70]"><p>Generated with {model}{cached ? " · served from cache" : " · based on the current request"}</p><TelemetryMeta provenance={provenance} /></div>;
}

export function AdvisorStudio({ location, profile, report }: AdvisorStudioProps) {
  const [active, setActive] = useState<Feature>("routine");
  const [busy, setBusy] = useState<Feature | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [routine, setRoutine] = useState<RoutineResponse | null>(null);
  const [indoor, setIndoor] = useState<IndoorResponse | null>(null);
  const [explanation, setExplanation] = useState<ExplanationResponse | null>(null);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [question, setQuestion] = useState("");
  const [chatMeta, setChatMeta] = useState<ChatResponse | null>(null);
  const requestEpoch = useRef(0);
  const locationKey = `${location.latitude.toFixed(4)}:${location.longitude.toFixed(4)}:${location.timezone}:${location.name}`;

  useEffect(() => {
    requestEpoch.current += 1;
    setBusy(null);
    setError(null);
    setRoutine(null);
    setIndoor(null);
    setExplanation(null);
    setTurns([]);
    setQuestion("");
    setChatMeta(null);
  }, [locationKey]);

  async function run(feature: Exclude<Feature, "chat">) {
    const epoch = requestEpoch.current;
    setBusy(feature);
    setError(null);
    try {
      const body = advisorRequest(location, profile);
      if (feature === "routine") {
        const response = await requestDailyRoutine(body);
        if (epoch === requestEpoch.current) setRoutine(response);
      }
      if (feature === "indoor") {
        const response = await requestIndoorGuide(body);
        if (epoch === requestEpoch.current) setIndoor(response);
      }
      if (feature === "explain") {
        const response = await requestPollutionExplanation(body);
        if (epoch === requestEpoch.current) setExplanation(response);
      }
    } catch (err) {
      if (epoch === requestEpoch.current) setError(err instanceof ApiClientError ? err.message : "Could not reach the AirAware advisor service.");
    } finally {
      if (epoch === requestEpoch.current) setBusy(null);
    }
  }

  async function ask(questionText = question) {
    const prompt = questionText.trim();
    if (prompt.length < 2 || busy) return;
    const epoch = requestEpoch.current;
    setBusy("chat");
    setError(null);
    try {
      const answer = await requestAdvisorChat({
        ...advisorRequest(location, profile),
        question: prompt,
        history: turns.slice(-8),
      });
      if (epoch === requestEpoch.current) {
        setTurns((previous) => [...previous, { role: "user" as const, content: prompt }, { role: "assistant" as const, content: answer.answer }].slice(-12));
        setChatMeta(answer);
        setQuestion("");
      }
    } catch (err) {
      if (epoch === requestEpoch.current) setError(err instanceof ApiClientError ? err.message : "Could not reach the AirAware advisor service.");
    } finally {
      if (epoch === requestEpoch.current) setBusy(null);
    }
  }

  const feature = FEATURES.find((item) => item.id === active)!;

  return (
    <section id="advisors" aria-label="AI environmental guides" className="mt-20 border-t border-[#292D29] pt-8 sm:pt-12">
      <div className="grid gap-7 lg:grid-cols-[0.75fr_1.7fr] lg:gap-16">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#315B46]">Field notes for everyday life</p>
          <h2 className="mt-3 max-w-sm font-editorial text-4xl leading-tight tracking-tight text-[#292D29] sm:text-5xl">Guidance shaped around your household.</h2>
          <p className="mt-4 max-w-md text-sm leading-6 text-[#686D65]">A set of practical guides grounded in the selected place's modeled air quality, forecast, weather and your household profile.</p>
          <div className="mt-6 border-y border-[#E8E6DF] py-3 text-xs leading-5 text-[#686D65]">
            Outdoor telemetry only. AirAware has no indoor sensors. Gemini responses are educational and do not replace official advisories or medical guidance.
          </div>
          <nav aria-label="Air quality guides" className="mt-7 grid grid-cols-2 gap-x-5 lg:grid-cols-1">
            {FEATURES.map((item) => (
              <button key={item.id} type="button" onClick={() => { setActive(item.id); setError(null); }} aria-current={active === item.id ? "page" : undefined}
                className={`flex items-center justify-between border-b border-[#E8E6DF] py-3 text-left transition-colors ${active === item.id ? "text-[#315B46]" : "text-[#686D65] hover:text-[#292D29]"}`}>
                <span><span className="mr-2 font-mono text-[10px] text-[#9A9C92]">{item.number}</span><span className="text-sm">{item.eyebrow}</span></span>
                {active === item.id && <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />}
              </button>
            ))}
          </nav>
        </div>

        <div className="min-h-[420px] border border-[#E8E6DF] bg-white px-5 py-6 sm:px-8 sm:py-8">
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[#315B46]">{feature.eyebrow} · {location.name}</p>
          <div className="mt-2 flex flex-wrap items-end justify-between gap-4 border-b border-[#E8E6DF] pb-5">
            <h3 className="font-editorial text-3xl leading-tight text-[#292D29] sm:text-4xl">{feature.title}</h3>
            {active !== "chat" && <button type="button" onClick={() => run(active)} disabled={busy !== null}
              className="inline-flex items-center gap-2 border border-[#315B46] bg-[#315B46] px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-[#274938] disabled:cursor-wait disabled:opacity-60">
              {busy === active ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : null}{busy === active ? "Working…" : feature.action}
            </button>}
          </div>

          {error && <ErrorMessage message={error} onRetry={() => active === "chat" ? ask() : run(active)} />}
          {busy && active === busy && <div className="py-12 text-center text-sm text-[#686D65]" role="status">Grounding advice in {location.name}'s latest available telemetry…</div>}

          {!busy && active === "routine" && !routine && <EmptyPrompt text="Create a morning, afternoon and evening plan using the current AQI, forecast, weather and household preferences." />}
          {!busy && active === "routine" && routine && <div className="pt-5">
            <h4 className="font-editorial text-2xl text-[#292D29]">{routine.headline}</h4>
            <p className="mt-1 text-[11px] font-semibold uppercase tracking-wider text-[#315B46]">
              {routine.schedule_day === "tomorrow" ? "Tomorrow" : "Today"} | {new Date(`${routine.schedule_date}T12:00:00`).toLocaleDateString(undefined, { dateStyle: "full" })}
            </p>
            <p className="mt-2 text-sm leading-6 text-[#686D65]">{routine.best_outdoor_window_summary}</p>
            <div className="mt-5 divide-y divide-[#E8E6DF] border-y border-[#E8E6DF]">
              {routine.schedule.map((block) => <article key={`${block.time_window}-${block.activity}`} className="grid gap-2 py-4 sm:grid-cols-[100px_1fr]">
                <p className="text-xs font-semibold uppercase tracking-wider text-[#315B46]">{block.daypart}<span className="mt-1 block font-normal normal-case tabular-nums">{block.time_window} local</span></p>
                <div><h5 className="text-sm font-semibold text-[#292D29]">{block.activity}</h5><p className="mt-1 text-xs leading-5 text-[#686D65]">{block.exposure_precaution}</p><p className="mt-1 text-xs leading-5 text-[#686D65]">Lower-emission idea: {block.emission_saving_tip}</p></div>
              </article>)}
            </div>
            <BulletList title="Commute and energy" items={routine.commute_and_energy_tips} />
            <ResultMeta model={routine.model_used} cached={routine.is_cached} provenance={routine.telemetry_provenance} />
          </div>}

          {!busy && active === "indoor" && !indoor && <EmptyPrompt text="Get ventilation, filtration, cooking and dust guidance based on the outdoor conditions. Indoor air is not measured by this app." />}
          {!busy && active === "indoor" && indoor && <div className="pt-5">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#315B46]">{VENTILATION_LABELS[indoor.ventilation_decision]}</p>
            <p className="mt-2 text-sm leading-6 text-[#292D29]">{indoor.ventilation_summary}</p>
            <div className="mt-5 divide-y divide-[#E8E6DF] border-y border-[#E8E6DF]">
              {indoor.actions.map((item) => <article key={item.title} className="py-3.5"><div className="flex flex-wrap justify-between gap-2"><h5 className="text-sm font-semibold text-[#292D29]">{item.title}</h5><span className="text-[10px] uppercase tracking-wider text-[#777A70]">{item.cost_tier.replace(/_/g, " ")} · {item.priority}</span></div><p className="mt-1 text-xs leading-5 text-[#686D65]">{item.rationale}</p></article>)}
            </div>
            <BulletList title="Reduce indoor sources" items={indoor.avoid_indoors} />
            <p className="mt-4 text-xs text-[#777A70]">General guidance from outdoor conditions; no indoor sensor readings are available.</p>
            <ResultMeta model={indoor.model_used} cached={indoor.is_cached} provenance={indoor.telemetry_provenance} />
          </div>}

          {!busy && active === "explain" && !explanation && <EmptyPrompt text="Explore all six pollutants in plain language, with current readings clearly separated from general explanations." />}
          {!busy && active === "explain" && explanation && <div className="pt-5">
            <p className="text-sm leading-6 text-[#292D29]">{explanation.overall_summary}</p>
            <p className="mt-3 text-xs leading-5 text-[#686D65]">{explanation.winter_smog_mechanics}</p>
            <div className="mt-5 divide-y divide-[#E8E6DF] border-y border-[#E8E6DF]">
              {explanation.pollutant_breakdowns.map((item) => <article key={item.pollutant} className="grid gap-2 py-3 sm:grid-cols-[100px_1fr]">
                <div><h5 className="text-sm font-semibold text-[#292D29]">{item.pollutant}</h5><span className="text-[10px] text-[#315B46]">{item.observed_value}</span></div>
                <div><p className="text-xs leading-5 text-[#292D29]">{item.family_impact_summary}</p><p className="mt-1 text-[11px] text-[#777A70]">Common sources: {item.likely_winter_sources}</p></div>
              </article>)}
            </div>
            <BulletList title="Household considerations" items={explanation.sensitive_group_guidance} />
            <ResultMeta model={explanation.model_used} cached={explanation.is_cached} provenance={explanation.telemetry_provenance} />
          </div>}

          {!busy && active === "chat" && <div className="pt-5">
            <div className="min-h-48 divide-y divide-[#E8E6DF]">
              {turns.length === 0 ? <div className="py-7 sm:py-9">
                <p className="max-w-xl font-editorial text-xl leading-7 text-[#686D65]">Ask about {location.name}'s modeled conditions, a recommendation, or a pollutant. Replies use this location's telemetry and your household profile.</p>
                <div className="mt-4 flex flex-wrap gap-2" aria-label="Suggested air quality questions">
                  {[
                    `Can you tell me the air quality of ${location.name}?`,
                    "What does the current AQI category mean?",
                    "How do the available PM2.5 and ozone forecasts compare?",
                  ].map((suggestion) => <button key={suggestion} type="button" onClick={() => void ask(suggestion)} disabled={busy !== null} className="border border-[#DCE5DA] bg-[#F7F6F2] px-3 py-2 text-left text-xs leading-5 text-[#315B46] hover:bg-[#DCE5DA] disabled:opacity-50">{suggestion}</button>)}
                </div>
              </div> : turns.map((turn, index) => <article key={`${index}-${turn.role}`} className="py-3"><p className="text-[10px] font-semibold uppercase tracking-wider text-[#315B46]">{turn.role === "user" ? "You" : "AirAware"}</p><p className="mt-1 whitespace-pre-wrap text-sm leading-6 text-[#292D29]">{turn.content}</p></article>)}
            </div>
            <form className="mt-4 flex gap-2 border-t border-[#E8E6DF] pt-4" onSubmit={(event) => { event.preventDefault(); void ask(); }}>
              <label className="sr-only" htmlFor="advisor-question">Your air quality question</label>
              <input id="advisor-question" value={question} onChange={(event) => setQuestion(event.target.value)} maxLength={600} minLength={2} placeholder="Ask about your local air…" className="min-w-0 flex-1 border-b border-[#C8C9C0] bg-transparent px-1 py-2 text-sm outline-none placeholder:text-[#9A9C92] focus:border-[#315B46]" />
              <button type="submit" disabled={busy !== null || question.trim().length < 2} className="inline-flex items-center gap-2 bg-[#315B46] px-3.5 py-2 text-xs font-semibold text-white disabled:opacity-50"><Send className="h-3.5 w-3.5" />Ask</button>
            </form>
            {chatMeta && <ResultMeta model={chatMeta.model_used} cached={chatMeta.is_cached} provenance={chatMeta.telemetry_provenance} />}
          </div>}

          {active !== "chat" && (routine || indoor || explanation) && <p className="mt-4 border-t border-[#E8E6DF] pt-3 text-[10px] leading-4 text-[#777A70]">{routine?.disclaimer ?? indoor?.disclaimer ?? explanation?.disclaimer}</p>}
        </div>
      </div>
      <div className="mt-5 flex flex-wrap gap-x-5 gap-y-1 text-[10px] text-[#777A70]">
        <span>Current US AQI: {report.current_us_aqi ?? "Unavailable"} ({report.category})</span>
        <span>{report.current_provenance.provider} · {report.current_provenance.is_cached ? "cached telemetry" : "latest retrieval"}</span>
        <span>Forecast: {report.hourly_forecast.length} supplied hours</span>
      </div>
    </section>
  );
}

function EmptyPrompt({ text }: { text: string }) {
  return <div className="py-10 sm:py-14"><p className="max-w-xl font-editorial text-xl leading-7 text-[#686D65]">{text}</p><p className="mt-4 text-[11px] uppercase tracking-wider text-[#9A9C92]">Select the action above to begin</p></div>;
}

function BulletList({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return <div className="mt-5"><h5 className="text-[10px] font-semibold uppercase tracking-wider text-[#315B46]">{title}</h5><ul className="mt-2 space-y-1.5">{items.map((item, index) => <li key={`${index}-${item}`} className="flex gap-2 text-xs leading-5 text-[#686D65]"><span className="text-[#315B46]">—</span>{item}</li>)}</ul></div>;
}
