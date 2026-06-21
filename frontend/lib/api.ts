// fetch wrapper —— 全部走 next rewrites，相对路径直达 backend 8077
import type {
  CreateRunReq,
  CreateRunResp,
  HealthResponse,
  InfoResponse,
  RunRecord,
  RunSnapshot,
} from "./types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, msg: string) {
    super(msg);
    this.status = status;
  }
}

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const data = await res.json();
      msg = (data?.detail as string) ?? msg;
    } catch {
      // ignore
    }
    throw new ApiError(res.status, msg);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => http<HealthResponse>("/health"),
  info: () => http<InfoResponse>("/api/info"),
  tools: () => http<Record<string, unknown>>("/api/tools"),
  listRuns: () => http<RunRecord[]>("/api/runs"),
  getRun: (id: string) => http<RunSnapshot>(`/api/runs/${id}`),
  createRun: (req: CreateRunReq) =>
    http<CreateRunResp>("/api/runs", {
      method: "POST",
      body: JSON.stringify({ autostart: true, ...req }),
    }),
  cancelRun: (id: string) =>
    http<{ ok: boolean }>(`/api/runs/${id}/cancel`, { method: "POST" }),
};
