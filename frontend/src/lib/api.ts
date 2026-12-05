import type {
  AnalysisResult,
  AnalyzeRequest,
  BriefExportRequest,
  BriefExportResponse,
} from "@/types/analysis";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

async function parseError(response: Response): Promise<string> {
  const body = await response.json().catch(() => null);
  if (body && typeof body.detail === "string") {
    return body.detail;
  }
  if (body && Array.isArray(body.detail) && body.detail[0]?.msg) {
    return String(body.detail[0].msg);
  }
  return `Request failed with status ${response.status}`;
}

export async function analyzeProjectRequest(
  payload: AnalyzeRequest
): Promise<AnalysisResult> {
  const response = await fetch(`${API_BASE_URL}/api/analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  return (await response.json()) as AnalysisResult;
}

export async function exportBrief(
  payload: BriefExportRequest
): Promise<BriefExportResponse> {
  const response = await fetch(`${API_BASE_URL}/api/briefs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  return (await response.json()) as BriefExportResponse;
}
