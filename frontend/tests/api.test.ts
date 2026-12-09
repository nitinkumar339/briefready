import assert from "node:assert/strict";
import test from "node:test";
import {
  ApiCancelledError,
  ApiHttpError,
  ApiTimeoutError,
  DEFAULT_ANALYZE_TIMEOUT_MS,
  DEFAULT_EXPORT_TIMEOUT_MS,
  LOCAL_API_BASE_URL,
  PRODUCTION_API_BASE_URL,
  analyzeProjectRequest,
  exportBrief,
  resolveApiBaseUrl,
} from "../src/lib/api";
import { DRAFT_NOTICE, TO_BE_CONFIRMED, type ProjectBrief } from "../src/types/analysis";

const MOCK_BRIEF: ProjectBrief = {
  draft_notice: DRAFT_NOTICE,
  project_type: "Website",
  project_objective: TO_BE_CONFIRMED,
  target_audience: TO_BE_CONFIRMED,
  website_type: TO_BE_CONFIRMED,
  pages_and_scope: [TO_BE_CONFIRMED],
  features: [TO_BE_CONFIRMED],
  user_authentication: TO_BE_CONFIRMED,
  payment_gateway: TO_BE_CONFIRMED,
  design_direction: TO_BE_CONFIRMED,
  responsive_requirements: TO_BE_CONFIRMED,
  integrations: [TO_BE_CONFIRMED],
  content_responsibility: TO_BE_CONFIRMED,
  technology_constraints: TO_BE_CONFIRMED,
  hosting_and_deployment: TO_BE_CONFIRMED,
  timeline: TO_BE_CONFIRMED,
  budget: TO_BE_CONFIRMED,
  maintenance: TO_BE_CONFIRMED,
};

test("resolveApiBaseUrl uses Render URL in production and localhost in local development", () => {
  assert.equal(resolveApiBaseUrl(undefined, "production"), PRODUCTION_API_BASE_URL);
  assert.equal(resolveApiBaseUrl("", "production"), PRODUCTION_API_BASE_URL);
  assert.equal(resolveApiBaseUrl("http://localhost:8000", "production"), PRODUCTION_API_BASE_URL);
  assert.equal(
    resolveApiBaseUrl("https://briefready-66hp.onrender.com/", "production"),
    "https://briefready-66hp.onrender.com"
  );
  assert.equal(resolveApiBaseUrl(undefined, "development"), LOCAL_API_BASE_URL);
  assert.equal(resolveApiBaseUrl("http://127.0.0.1:8080/", "development"), "http://127.0.0.1:8080");

  const prevApiUrl = process.env.NEXT_PUBLIC_API_URL;
  process.env.NEXT_PUBLIC_API_URL = "https://briefready-66hp.onrender.com/";
  try {
    assert.equal(resolveApiBaseUrl(), "https://briefready-66hp.onrender.com");
  } finally {
    if (prevApiUrl === undefined) {
      delete process.env.NEXT_PUBLIC_API_URL;
    } else {
      process.env.NEXT_PUBLIC_API_URL = prevApiUrl;
    }
  }
});

test("timeout defaults match backend and local Qwen3 inference envelope", () => {
  assert.equal(DEFAULT_ANALYZE_TIMEOUT_MS, 240_000);
  assert.equal(DEFAULT_EXPORT_TIMEOUT_MS, 30_000);
});

test("analyzeProjectRequest raises ApiTimeoutError when timeout elapses", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = ((_input: RequestInfo | URL, init?: RequestInit) =>
    new Promise((_resolve, reject) => {
      init?.signal?.addEventListener(
        "abort",
        () => reject(new DOMException("Aborted", "AbortError")),
        { once: true }
      );
    })) as typeof fetch;

  try {
    await assert.rejects(
      () => analyzeProjectRequest({ text: "Need a website." }, { timeoutMs: 15 }),
      (err: unknown) =>
        err instanceof ApiTimeoutError &&
        err.timeoutMs === 15 &&
        err.message.includes("timed out")
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("caller AbortController cancellation raises ApiCancelledError instead of timeout or generic error", async () => {
  const originalFetch = globalThis.fetch;
  const userController = new AbortController();

  globalThis.fetch = ((_input: RequestInfo | URL, init?: RequestInit) =>
    new Promise((_resolve, reject) => {
      init?.signal?.addEventListener(
        "abort",
        () => reject(new DOMException("User cancelled", "AbortError")),
        { once: true }
      );
      setTimeout(() => userController.abort(), 5);
    })) as typeof fetch;

  try {
    await assert.rejects(
      () =>
        analyzeProjectRequest(
          { text: "Need a website." },
          { signal: userController.signal, timeoutMs: 5000 }
        ),
      (err: unknown) => err instanceof ApiCancelledError
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("pre-aborted caller signal throws ApiCancelledError before calling fetch", async () => {
  const originalFetch = globalThis.fetch;
  let fetchCalled = false;
  globalThis.fetch = (() => {
    fetchCalled = true;
    return Promise.reject(new Error("Should not fetch"));
  }) as typeof fetch;

  const controller = new AbortController();
  controller.abort();

  try {
    await assert.rejects(
      () => exportBrief({ brief: MOCK_BRIEF, format: "markdown" }, { signal: controller.signal }),
      (err: unknown) => err instanceof ApiCancelledError
    );
    assert.equal(fetchCalled, false);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("HTTP error responses raise ApiHttpError with status and errorCode", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (async () =>
    new Response(
      JSON.stringify({
        detail: "AI service is currently unavailable.",
        error_code: "AI_SERVICE_UNAVAILABLE",
      }),
      { status: 503, headers: { "Content-Type": "application/json" } }
    )) as typeof fetch;

  try {
    await assert.rejects(
      () => analyzeProjectRequest({ text: "Need a website." }),
      (err: unknown) =>
        err instanceof ApiHttpError &&
        err.status === 503 &&
        err.errorCode === "AI_SERVICE_UNAVAILABLE" &&
        err.message === "AI service is currently unavailable."
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
