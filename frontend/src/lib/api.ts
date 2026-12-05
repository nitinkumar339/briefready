import type { AnalyzeRequest, AnalyzeResponse } from "@/types/analysis";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

/**
 * Typed client stub for POST /api/analyze.
 * Full UI integration will be implemented in subsequent phases.
 */
export async function analyzeProjectRequest(
  payload: AnalyzeRequest
): Promise<AnalyzeResponse> {
  const response = await fetch(`${API_BASE_URL}/api/analyze`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errorBody = await response.json().catch(() => ({}));
    throw new Error(
      errorBody.detail ?? `Request failed with status ${response.status}`
    );
  }

  return (await response.json()) as AnalyzeResponse;
}
