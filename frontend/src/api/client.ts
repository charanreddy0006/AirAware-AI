import type {
  AirQualityReport,
  LocationResult,
  LocationSearchResponse,
} from "../types/airQuality";
import type {
  AdvisorRequest,
  ChatResponse,
  ChatTurn,
  ExplanationResponse,
  IndoorResponse,
  RoutineResponse,
} from "../types/advisor";
import { validateTelemetryResponse } from "../utils/telemetrySnapshot";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

export class ApiClientError extends Error {
  status: number;
  code: string;
  rateLimited: boolean;
  retryAfterSeconds: number | null;

  constructor(
    message: string,
    status: number,
    code = "api_error",
    options: { rateLimited?: boolean; retryAfterSeconds?: number | null } = {}
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.rateLimited = options.rateLimited ?? false;
    this.retryAfterSeconds = options.retryAfterSeconds ?? null;
  }
}

async function parseErrorResponse(response: Response): Promise<ApiClientError> {
  try {
    const body = (await response.json()) as {
      error?: {
        code?: string;
        message?: string;
        details?: { rate_limited?: boolean; retry_after_seconds?: number };
      };
      detail?: string;
    };
    if (body?.error?.message) {
      const code = body.error.code ?? "api_error";
      const rateLimited = body.error.details?.rate_limited === true;
      const retryAfterHeader = response.headers?.get?.("Retry-After");
      const headerRetryAfter = retryAfterHeader ? Number(retryAfterHeader) : Number.NaN;
      const bodyRetryAfter = body.error.details?.retry_after_seconds;
      const retryAfterSeconds = Number.isFinite(bodyRetryAfter)
        ? bodyRetryAfter
        : Number.isFinite(headerRetryAfter) && headerRetryAfter >= 0
          ? headerRetryAfter
          : null;
      const message = rateLimited
        ? "Open-Meteo is temporarily rate-limiting environmental data requests."
        : code === "ai_ungrounded_measurement"
        ? "The AI response included a measurement or time that could not be verified against the available telemetry. Please retry."
        : body.error.message;
      return new ApiClientError(message, response.status, code, {
        rateLimited,
        retryAfterSeconds,
      });
    }
    if (typeof body?.detail === "string") {
      return new ApiClientError(body.detail, response.status, "validation_error");
    }
  } catch {
    // Ignore non-JSON error body
  }
  return new ApiClientError(
    `Request failed with HTTP ${response.status}`,
    response.status
  );
}

export async function searchLocations(
  query: string,
  signal?: AbortSignal
): Promise<LocationSearchResponse> {
  const params = new URLSearchParams({ q: query.trim(), count: "6" });
  const response = await fetch(`${API_BASE}/api/locations/search?${params.toString()}`, {
    signal,
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  const body: unknown = await response.json();
  if (
    !body ||
    typeof body !== "object" ||
    !Array.isArray((body as LocationSearchResponse).results)
  ) {
    throw new ApiClientError("Location search returned an invalid response.", response.status, "invalid_response");
  }
  const result = body as LocationSearchResponse;
  result.results = result.results.filter((item) =>
    typeof item?.name === "string" &&
    Number.isFinite(item.latitude) &&
    Number.isFinite(item.longitude)
  );
  return result;
}

export async function fetchAirQuality(
  location: Pick<LocationResult, "latitude" | "longitude" | "timezone" | "name">,
  signal?: AbortSignal
): Promise<{
  report: AirQualityReport;
  rateLimited: boolean;
  retryAfterSeconds: number | null;
}> {
  const params = new URLSearchParams({
    lat: location.latitude.toFixed(4),
    lon: location.longitude.toFixed(4),
    timezone: location.timezone.trim() || "auto",
    name: location.name || "Selected Location",
  });
  const response = await fetch(`${API_BASE}/api/air-quality?${params.toString()}`, {
    signal,
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  const body: unknown = await response.json();
  const report = validateTelemetryResponse(body, location);
  if (!report) {
    throw new ApiClientError(
      "Air-quality service returned an invalid telemetry report.",
      response.status,
      "invalid_response",
    );
  }
  const retryAfterHeader = response.headers?.get?.("Retry-After");
  const parsedRetryAfter = retryAfterHeader ? Number(retryAfterHeader) : Number.NaN;
  return {
    report,
    rateLimited: response.headers?.get?.("X-Provider-Rate-Limited") === "true",
    retryAfterSeconds:
      Number.isFinite(parsedRetryAfter) && parsedRetryAfter >= 0 ? parsedRetryAfter : null,
  };
}

async function postAdvisor<T>(
  endpoint: "routine" | "indoor" | "explain" | "chat",
  body: AdvisorRequest | (AdvisorRequest & { question: string; history: ChatTurn[] })
): Promise<T> {
  const response = await fetch(`${API_BASE}/api/advisor/${endpoint}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw await parseErrorResponse(response);
  return (await response.json()) as T;
}

export const requestDailyRoutine = (body: AdvisorRequest) =>
  postAdvisor<RoutineResponse>("routine", body);
export const requestIndoorGuide = (body: AdvisorRequest) =>
  postAdvisor<IndoorResponse>("indoor", body);
export const requestPollutionExplanation = (body: AdvisorRequest) =>
  postAdvisor<ExplanationResponse>("explain", body);
export const requestAdvisorChat = (
  body: AdvisorRequest & { question: string; history: ChatTurn[] }
) => postAdvisor<ChatResponse>("chat", body);
