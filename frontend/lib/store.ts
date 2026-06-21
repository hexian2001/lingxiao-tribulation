"use client";
import { create } from "zustand";
import type {
  Fact,
  Intent,
  PlanGraph,
  RunRecord,
  RunSnapshot,
  Step,
  WSEvent,
} from "./types";

interface RunSliceState {
  record: RunRecord | null;
  plan: PlanGraph | null;
  facts: Fact[];
  intents: Intent[];
  toolCalls: Array<{
    id: string;
    step_id?: string;
    tool: string;
    args?: Record<string, unknown>;
    ok?: boolean;
    stdout?: string;
    stderr?: string;
    started_at?: number;
    ended_at?: number;
    parsed?: Record<string, unknown>;
  }>;
  thoughts: Array<{ step_id?: string; agent?: string; text: string; ts: number }>;
  logs: Array<{ level: string; msg: string; ts: number }>;
}

interface StoreState {
  runsIndex: RunRecord[];
  setRunsIndex: (r: RunRecord[]) => void;
  upsertRunInIndex: (r: RunRecord) => void;

  current: Record<string, RunSliceState>;
  hydrate: (snap: RunSnapshot) => void;
  applyEvent: (e: WSEvent) => void;
  reset: (runId: string) => void;
}

const empty = (): RunSliceState => ({
  record: null,
  plan: null,
  facts: [],
  intents: [],
  toolCalls: [],
  thoughts: [],
  logs: [],
});

export const useStore = create<StoreState>((set) => ({
  runsIndex: [],
  setRunsIndex: (r) => set({ runsIndex: r }),
  upsertRunInIndex: (r) =>
    set((s) => {
      const idx = s.runsIndex.findIndex((x) => x.id === r.id);
      const next = s.runsIndex.slice();
      if (idx >= 0) next[idx] = r;
      else next.unshift(r);
      return { runsIndex: next };
    }),

  current: {},

  hydrate: (snap) =>
    set((s) => ({
      current: {
        ...s.current,
        [snap.record.id]: {
          ...empty(),
          record: snap.record,
          plan: snap.plan,
          facts: snap.blackboard?.facts ?? [],
          intents: snap.blackboard?.intents ?? [],
        },
      },
    })),

  applyEvent: (e) =>
    set((s) => {
      const slice = s.current[e.run_id] ?? empty();
      const next: RunSliceState = { ...slice };
      const p = e.payload as Record<string, unknown>;
      switch (e.event) {
        case "run.created": {
          next.record = (p as unknown as RunRecord) ?? next.record;
          break;
        }
        case "run.status": {
          if (next.record && typeof p?.status === "string") {
            next.record = { ...next.record, status: p.status as RunRecord["status"] };
          }
          break;
        }
        case "run.finished": {
          if (next.record) {
            next.record = {
              ...next.record,
              status: (p?.status as RunRecord["status"]) ?? next.record.status,
              flags: (p?.flags as string[]) ?? next.record.flags,
              score: (p?.score as RunRecord["score"]) ?? next.record.score,
              ended_at: (p?.ended_at as number) ?? next.record.ended_at,
            };
          }
          break;
        }
        case "plan.snapshot": {
          next.plan = p as unknown as PlanGraph;
          break;
        }
        case "step.status": {
          if (next.plan) {
            const sid = p?.id as string;
            const status = p?.status as Step["status"];
            const cur = next.plan.steps[sid];
            if (cur) {
              const updated: Step = {
                ...cur,
                status: status ?? cur.status,
                started_at: (p?.started_at as number) ?? cur.started_at,
                ended_at: (p?.ended_at as number) ?? cur.ended_at,
                output_summary:
                  (p?.output_summary as string) ?? cur.output_summary,
              };
              next.plan = {
                ...next.plan,
                steps: { ...next.plan.steps, [sid]: updated },
              };
            }
          }
          break;
        }
        case "fact.added": {
          const f = p as unknown as Fact;
          if (f && !next.facts.find((x) => x.id === f.id)) {
            next.facts = next.facts.concat(f);
          }
          break;
        }
        case "intent.added": {
          const it = p as unknown as Intent;
          if (it && !next.intents.find((x) => x.id === it.id)) {
            next.intents = next.intents.concat(it);
          }
          break;
        }
        case "tool.call": {
          next.toolCalls = next.toolCalls.concat({
            id: (p?.id as string) ?? `tc-${e.ts}`,
            step_id: p?.step_id as string | undefined,
            tool: (p?.tool as string) ?? "tool",
            args: p?.args as Record<string, unknown> | undefined,
            started_at: e.ts,
          });
          break;
        }
        case "tool.result": {
          const id = p?.id as string;
          next.toolCalls = next.toolCalls.map((tc) =>
            tc.id === id
              ? {
                  ...tc,
                  ok: p?.ok as boolean,
                  stdout: p?.stdout as string,
                  stderr: p?.stderr as string,
                  ended_at: e.ts,
                  parsed: p?.parsed as Record<string, unknown> | undefined,
                }
              : tc
          );
          break;
        }
        case "agent.thought": {
          next.thoughts = next.thoughts.concat({
            step_id: p?.step_id as string | undefined,
            agent: p?.agent as string | undefined,
            text: (p?.text as string) ?? "",
            ts: e.ts,
          });
          break;
        }
        case "log": {
          next.logs = next.logs.concat({
            level: (p?.level as string) ?? "info",
            msg: (p?.msg as string) ?? "",
            ts: e.ts,
          });
          break;
        }
      }
      return { current: { ...s.current, [e.run_id]: next } };
    }),

  reset: (runId) =>
    set((s) => {
      const c = { ...s.current };
      delete c[runId];
      return { current: c };
    }),
}));
