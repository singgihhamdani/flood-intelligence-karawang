import type { ApiEnvelope, ProblemDetail } from "@/lib/api/types";

export class ApiProblemError extends Error {
  readonly status: number;
  readonly problem: ProblemDetail;

  constructor(problem: ProblemDetail) {
    super(problem.detail || problem.title);
    this.name = "ApiProblemError";
    this.status = problem.status;
    this.problem = problem;
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      Accept: "application/json",
      ...init?.headers,
    },
  });

  if (!response.ok) {
    let problem: ProblemDetail;
    try {
      problem = (await response.json()) as ProblemDetail;
    } catch {
      problem = {
        type: "about:blank",
        title: response.statusText || "Request Error",
        status: response.status,
        detail: `Permintaan ke ${path} gagal dengan status HTTP ${response.status}.`,
      };
    }
    throw new ApiProblemError(problem);
  }

  const envelope = (await response.json()) as ApiEnvelope<T>;
  return envelope.data;
}
