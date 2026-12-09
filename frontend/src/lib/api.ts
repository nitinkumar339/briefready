import type {
  AnalysisResult,
  AnalyzeRequest,
  BriefExportRequest,
  BriefExportResponse,
} from "@/types/analysis";

export const LOCAL_API_BASE_URL = "http://localhost:8000";
export const PRODUCTION_API_BASE_URL = "https://briefready-66hp.onrender.com";

function isLocalUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    return (
      parsed.hostname === "localhost" ||
      parsed.hostname === "127.0.0.1" ||
      parsed.hostname === "0.0.0.0" ||
      parsed.hostname === "::1"
    );
  } catch {
    return false;
  }
}

export function resolveApiBaseUrl(
  configuredUrl = process.env.NEXT_PUBLIC_API_URL ||
    process.env.NEXT_PUBLIC_API_BASE_URL,
  nodeEnv = process.env.NODE_ENV
): string {
  const trimmed = configuredUrl?.trim().replace(/\/+$/, "");
  const isProd = nodeEnv === "production";

  if (trimmed) {
    if (isProd && isLocalUrl(trimmed)) {
      return PRODUCTION_API_BASE_URL;
    }
    return trimmed;
  }

  return isProd ? PRODUCTION_API_BASE_URL : LOCAL_API_BASE_URL;
}

const API_BASE_URL = resolveApiBaseUrl();

export const DEFAULT_ANALYZE_TIMEOUT_MS = 240_000;
export const DEFAULT_EXPORT_TIMEOUT_MS = 30_000;

export class ApiCancelledError extends Error {
  constructor(message = "Request cancelled by user.") {
    super(message);
    this.name = "ApiCancelledError";
  }
}

export class ApiTimeoutError extends Error {
  readonly timeoutMs: number;

  constructor(timeoutMs: number, message?: string) {
    const seconds = Math.max(1, Math.round(timeoutMs / 1000));
    super(
      message ??
        `Request timed out after ${seconds}s while waiting for the server.`
    );
    this.name = "ApiTimeoutError";
    this.timeoutMs = timeoutMs;
  }
}

export class ApiHttpError extends Error {
  readonly status: number;
  readonly errorCode?: string;

  constructor(message: string, status: number, errorCode?: string) {
    super(message);
    this.name = "ApiHttpError";
    this.status = status;
    this.errorCode = errorCode;
  }
}

export interface ApiRequestOptions {
  signal?: AbortSignal;
  timeoutMs?: number;
}

async function parseHttpError(response: Response): Promise<ApiHttpError> {
  const body = await response.json().catch(() => null);
  const errorCode =
    body && typeof body.error_code === "string" ? body.error_code : undefined;

  if (body && typeof body.detail === "string") {
    return new ApiHttpError(body.detail, response.status, errorCode);
  }
  if (body && Array.isArray(body.detail) && body.detail[0]?.msg) {
    return new ApiHttpError(
      String(body.detail[0].msg),
      response.status,
      errorCode
    );
  }
  return new ApiHttpError(
    `Request failed with status ${response.status}`,
    response.status,
    errorCode
  );
}

function isAbortLikeError(err: unknown): boolean {
  return (
    err instanceof Error &&
    (err.name === "AbortError" || err.name === "TimeoutError")
  );
}

async function fetchJsonWithAbort<T>(
  url: string,
  payload: unknown,
  options: ApiRequestOptions | undefined,
  defaultTimeoutMs: number
): Promise<T> {
  const callerSignal = options?.signal;
  if (callerSignal?.aborted) {
    throw new ApiCancelledError();
  }

  const timeoutMs = options?.timeoutMs ?? defaultTimeoutMs;
  const controller = new AbortController();
  let timedOut = false;
  let timerId: ReturnType<typeof setTimeout> | null = null;

  const onCallerAbort = () => {
    controller.abort(callerSignal?.reason);
  };

  if (callerSignal) {
    callerSignal.addEventListener("abort", onCallerAbort, { once: true });
  }

  if (timeoutMs > 0) {
    timerId = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);
  }

  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    if (!response.ok) {
      throw await parseHttpError(response);
    }

    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiHttpError || err instanceof ApiCancelledError || err instanceof ApiTimeoutError) {
      throw err;
    }
    if (timedOut) {
      throw new ApiTimeoutError(timeoutMs);
    }
    if (callerSignal?.aborted || (controller.signal.aborted && !timedOut) || isAbortLikeError(err)) {
      throw new ApiCancelledError();
    }
    throw err;
  } finally {
    if (timerId !== null) {
      clearTimeout(timerId);
    }
    if (callerSignal) {
      callerSignal.removeEventListener("abort", onCallerAbort);
    }
  }
}

export async function analyzeProjectRequest(
  payload: AnalyzeRequest,
  options?: ApiRequestOptions
): Promise<AnalysisResult> {
  return fetchJsonWithAbort<AnalysisResult>(
    `${API_BASE_URL}/api/analyze`,
    payload,
    options,
    DEFAULT_ANALYZE_TIMEOUT_MS
  );
}

export async function exportBrief(
  payload: BriefExportRequest,
  options?: ApiRequestOptions
): Promise<BriefExportResponse> {
  return fetchJsonWithAbort<BriefExportResponse>(
    `${API_BASE_URL}/api/briefs`,
    payload,
    options,
    DEFAULT_EXPORT_TIMEOUT_MS
  );
}
