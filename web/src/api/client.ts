import { ApiError, type Constraints, type PlanResult } from "./types";
import { demoInterpret, demoPlan } from "./demo";

const API_URL = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export const isDemoMode =
  import.meta.env.VITE_DEMO_MODE === "true" ||
  (typeof window !== "undefined" && new URLSearchParams(window.location.search).has("demo"));

async function post<T>(path: string, body: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API_URL + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError("I couldn't reach the scheduling service.", "unavailable");
  }
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data as T;
  const detail = readDetail(data);
  if (response.status === 422) throw new ApiError(detail ?? "Something in your request needs another look.", "needs_info");
  throw new ApiError(detail ?? `The scheduling service returned an error (${response.status}).`, "unavailable");
}

/** FastAPI sends either {"detail": "text"} or a list of validation errors. */
function readDetail(data: unknown): string | null {
  const detail = (data as { detail?: unknown })?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg.replace(/^Value error, /, "");
  }
  return null;
}

export function interpret(message: string): Promise<Constraints> {
  if (isDemoMode) return demoInterpret(message);
  return post<{ constraints: Constraints }>("/interpret", { message }).then((r) => r.constraints);
}

export function plan(constraints: Constraints, topK = 3): Promise<PlanResult> {
  if (isDemoMode) return demoPlan(constraints);
  return post<PlanResult>("/plan", { constraints, top_k: topK });
}
