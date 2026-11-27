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

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

export class ApiClientError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
  }
}

async function parseErrorResponse(response: Response): Promise<ApiClientError> {
  try {
    const body = (await response.json()) as {
      error?: { code?: string; message?: string };
      detail?: string;
    };
    if (body?.error?.message) {
      const code = body.error.code ?? "api_error";
      const message = code === "ai_ungrounded_measurement"
        ? "The reply included a measurement or time not present in the supplied telemetry. Try again or ask about the selected location."
        : body.error.message;
      return new ApiClientError(
        message,
        response.status,
        code
      );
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
): Promise<AirQualityReport> {
  const params = new URLSearchParams({
    lat: location.latitude.toString(),
    lon: location.longitude.toString(),
    timezone: location.timezone || "auto",
    name: location.name || "Selected Location",
  });
  const response = await fetch(`${API_BASE}/api/air-quality?${params.toString()}`, {
    signal,
  });
  if (!response.ok) {
    throw await parseErrorResponse(response);
  }
  return (await response.json()) as AirQualityReport;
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
