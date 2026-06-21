// 与 backend/app/core/schemas.py 对齐的 TS 类型

export type FactKind =
  | "target"
  | "surface"
  | "vuln"
  | "credential"
  | "flag"
  | "note"
  | "error";

export type Confidence = "confirmed" | "likely" | "tentative";

export interface Fact {
  id: string;
  kind: FactKind;
  title: string;
  content: string;
  confidence: Confidence;
  tags: string[];
  source_step_id?: string | null;
  source_agent?: string | null;
  evidence: Array<Record<string, unknown>>;
  created_at: number;
}

export interface Intent {
  id: string;
  title: string;
  content: string;
  priority: number;
  tags: string[];
  resolved: boolean;
  created_at: number;
}

export type StepStatus =
  | "pending"
  | "ready"
  | "running"
  | "succeeded"
  | "failed"
  | "skipped";

export type StepKind = "recon" | "enumerate" | "exploit" | "post" | "report";

export interface Step {
  id: string;
  title: string;
  kind: StepKind;
  rationale: string;
  agent_role: string;
  suggested_tools: string[];
  inputs: Record<string, unknown>;
  depends_on: string[];
  status: StepStatus;
  visits: number;
  value: number;
  difficulty: number;
  parent_id?: string | null;
  children_ids: string[];
  started_at?: number | null;
  ended_at?: number | null;
  output_summary: string;
  produced_fact_ids: string[];
}

export interface PlanGraph {
  id: string;
  goal: string;
  target: string;
  steps: Record<string, Step>;
  root_step_ids: string[];
  created_at: number;
  updated_at: number;
}

export type RunStatus =
  | "queued"
  | "running"
  | "succeeded"
  | "failed"
  | "cancelled";

export interface RunRecord {
  id: string;
  goal: string;
  target: string;
  status: RunStatus;
  plan_id?: string | null;
  flags: string[];
  score?: Record<string, unknown> | null;
  started_at: number;
  ended_at?: number | null;
  notes: string[];
}

export interface ToolCall {
  id: string;
  tool: string;
  args: Record<string, unknown>;
  started_at: number;
  ended_at?: number | null;
  ok: boolean;
  stdout: string;
  stderr: string;
  parsed: Record<string, unknown>;
}

export type WSEventName =
  | "run.created"
  | "run.status"
  | "plan.snapshot"
  | "step.status"
  | "fact.added"
  | "intent.added"
  | "tool.call"
  | "tool.result"
  | "log"
  | "agent.thought"
  | "run.finished";

export interface WSEvent<T = Record<string, unknown>> {
  event: WSEventName;
  run_id: string;
  ts: number;
  payload: T;
}

export interface RunSnapshot {
  record: RunRecord;
  plan: PlanGraph | null;
  blackboard: {
    run_id: string;
    facts: Fact[];
    intents: Intent[];
    superseded?: Record<string, string[]>;
  };
}

export interface InfoResponse {
  name: string;
  version: string;
  model: string;
  tools: string[];
  bench_ports: Record<string, number>;
}

export interface CreateRunReq {
  goal: string;
  target: string;
  autostart?: boolean;
}

export interface CreateRunResp {
  run_id: string;
  status: RunStatus;
}

export interface HealthResponse {
  status: string;
  model: string;
  host: string;
  port: number;
}
