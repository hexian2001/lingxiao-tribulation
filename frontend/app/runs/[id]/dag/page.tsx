"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "reactflow";
import "reactflow/dist/style.css";
import { motion, AnimatePresence } from "framer-motion";
import { ArrowLeft, X } from "lucide-react";

import { api } from "@/lib/api";
import { useRunSocket } from "@/lib/ws";
import { useStore } from "@/lib/store";
import type { PlanGraph, Step } from "@/lib/types";
import DagNode, { type DagNodeData } from "@/components/DagNode";
import DagEdge from "@/components/DagEdge";
import RuneIcon from "@/components/RuneIcon";

const nodeTypes = { hex: DagNode };
const edgeTypes = { sword: DagEdge };

interface LayoutOptions {
  width: number;
  height: number;
  hgap: number;
  vgap: number;
}

/**
 * 简易拓扑分层：每个 step 的 layer = max(parent.layer)+1
 * 同 layer 内按 id 字母排，避免抖动；x = layer * (width+hgap)，y = pos * (height+vgap)
 */
function layoutPlan(plan: PlanGraph, opts: LayoutOptions) {
  const { width, height, hgap, vgap } = opts;
  const steps = Object.values(plan.steps);
  const layer = new Map<string, number>();
  const remaining = new Set(steps.map((s) => s.id));
  let safety = 1000;
  while (remaining.size && safety-- > 0) {
    for (const id of Array.from(remaining)) {
      const s = plan.steps[id];
      if (!s) {
        remaining.delete(id);
        continue;
      }
      const deps = (s.depends_on ?? []).filter((d) => plan.steps[d]);
      if (deps.length === 0) {
        layer.set(id, 0);
        remaining.delete(id);
        continue;
      }
      if (deps.every((d) => layer.has(d))) {
        const v = Math.max(...deps.map((d) => layer.get(d) ?? 0)) + 1;
        layer.set(id, v);
        remaining.delete(id);
      }
    }
  }
  // 任何残留（环）兜底为 0
  for (const id of remaining) layer.set(id, 0);

  // 每层 step 列
  const byLayer = new Map<number, string[]>();
  for (const s of steps) {
    const l = layer.get(s.id) ?? 0;
    const arr = byLayer.get(l) ?? [];
    arr.push(s.id);
    byLayer.set(l, arr);
  }
  for (const arr of byLayer.values()) arr.sort();

  const nodes: Node<DagNodeData>[] = [];
  for (const [l, ids] of byLayer) {
    ids.forEach((id, idx) => {
      const s = plan.steps[id];
      if (!s) return;
      nodes.push({
        id,
        type: "hex",
        position: { x: l * (width + hgap), y: idx * (height + vgap) },
        data: { step: s },
        draggable: true,
      });
    });
  }

  const edges: Edge[] = [];
  for (const s of steps) {
    for (const dep of s.depends_on ?? []) {
      if (!plan.steps[dep]) continue;
      const isActive =
        s.status === "running" ||
        plan.steps[dep]?.status === "running" ||
        (s.status === "ready" && plan.steps[dep]?.status === "succeeded");
      edges.push({
        id: `${dep}->${s.id}`,
        source: dep,
        target: s.id,
        type: "sword",
        data: { active: isActive },
      });
    }
  }
  return { nodes, edges };
}

export default function DagPage({ params }: { params: { id: string } }) {
  const runId = params.id;
  const slice = useStore((s) => s.current[runId]);
  const hydrate = useStore((s) => s.hydrate);
  const applyEvent = useStore((s) => s.applyEvent);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  // 初次拉一次 snapshot；WS replay 也会补齐
  useEffect(() => {
    let cancelled = false;
    api
      .getRun(runId)
      .then((snap) => !cancelled && hydrate(snap))
      .catch(() => !cancelled && setErr("无法获取 run 快照"));
    return () => {
      cancelled = true;
    };
  }, [runId, hydrate]);

  const { status: wsStatus } = useRunSocket(runId, {
    onEvent: (e) => applyEvent(e),
  });

  const plan = slice?.plan ?? null;
  const record = slice?.record ?? null;

  const { nodes, edges } = useMemo(() => {
    if (!plan) return { nodes: [] as Node<DagNodeData>[], edges: [] as Edge[] };
    return layoutPlan(plan, { width: 220, height: 96, hgap: 100, vgap: 36 });
  }, [plan]);

  const selected = selectedId && plan ? plan.steps[selectedId] ?? null : null;

  const stepThoughts = useMemo(
    () =>
      (slice?.thoughts ?? []).filter(
        (t) => !selectedId || t.step_id === selectedId
      ),
    [slice?.thoughts, selectedId]
  );
  const stepCalls = useMemo(
    () =>
      (slice?.toolCalls ?? []).filter(
        (c) => !selectedId || c.step_id === selectedId
      ),
    [slice?.toolCalls, selectedId]
  );

  return (
    <div className="rise-in flex flex-col gap-5 h-[calc(100vh-7.5rem)]">
      <header className="flex items-end justify-between gap-4 flex-wrap">
        <div className="min-w-0">
          <Link
            href="/runs"
            className="inline-flex items-center gap-2 text-[11px] uppercase tracking-[0.24em] font-mono opacity-65 hover:opacity-100 hover:text-[color:var(--jin)] transition-colors"
          >
            <ArrowLeft size={12} /> back
          </Link>
          <div className="title-rule mt-2 text-[color:var(--jin)]">
            <span className="font-display text-[12px] uppercase tracking-[0.42em]">天 衍 图</span>
          </div>
          <h1 className="mt-1 font-display text-[22px] tracking-[0.06em] truncate max-w-[60ch]">
            {record?.goal ?? `run · ${runId.slice(-8)}`}
          </h1>
          <div className="mt-1 flex items-center gap-3 text-[11px] font-mono uppercase tracking-[0.18em] opacity-65">
            <span>id {runId.slice(-10)}</span>
            <span className="opacity-40">·</span>
            <span className="truncate max-w-[40ch]">{record?.target ?? "—"}</span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {record && (
            <span className="badge" data-tone={
              record.status === "succeeded" ? "jin" :
              record.status === "running" ? "yu" :
              record.status === "failed" || record.status === "cancelled" ? "zhu" : "yin"
            }>
              <span className="dot" />
              {record.status}
            </span>
          )}
          <span className="badge" data-tone={wsStatus === "open" ? "yu" : "dim"}>
            <span className="dot" />
            ws · {wsStatus}
          </span>
          <Link
            href={`/runs/${runId}/blackboard`}
            className="inline-flex items-center gap-2 px-3 py-2 text-[11px] uppercase tracking-[0.22em] font-mono opacity-80 hover:opacity-100 hover:text-[color:var(--jin)] transition-colors"
          >
            <RuneIcon name="blackboard" size={14} tone="yin" />
            丹炉
          </Link>
        </div>
      </header>

      <div className="card hairline relative flex-1 overflow-hidden min-h-[480px]">
        {err && (
          <div className="absolute top-3 left-3 z-10 text-[12px] font-mono text-[color:var(--zhu)]/85 border border-[color:var(--zhu)]/40 bg-[color:var(--ink)] rounded px-2 py-1">
            {err}
          </div>
        )}
        {(!plan || nodes.length === 0) && !err && (
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <div className="text-center opacity-60 max-w-[40ch]">
              <div className="font-display text-[14px] tracking-[0.18em] text-[color:var(--jin)] mb-2">
                等待 plan.snapshot
              </div>
              <p className="text-[12px] font-mono leading-relaxed">
                run 启动后将由 planner 推演 DAG。
                <br />
                若 backend 未起，此处保持空白。
              </p>
            </div>
          </div>
        )}

        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          fitView
          fitViewOptions={{ padding: 0.18 }}
          onNodeClick={(_, n) => setSelectedId(n.id)}
          onPaneClick={() => setSelectedId(null)}
          proOptions={{ hideAttribution: true }}
          minZoom={0.3}
          maxZoom={1.6}
        >
          <Background
            variant={BackgroundVariant.Dots}
            gap={28}
            size={1}
            color="rgba(203,213,245,0.10)"
          />
          <Controls position="bottom-right" showInteractive={false} />
          <MiniMap
            pannable
            zoomable
            maskColor="rgba(3,6,13,0.85)"
            nodeColor={(n) => {
              const s = (n.data as DagNodeData)?.step?.status;
              if (s === "succeeded") return "#f5c66b";
              if (s === "running") return "#7ee2c4";
              if (s === "failed") return "#e8556d";
              return "#cbd5f5";
            }}
            nodeStrokeWidth={2}
          />
        </ReactFlow>

        <AnimatePresence>
          {selected && (
            <StepDrawer
              key={selected.id}
              step={selected}
              thoughts={stepThoughts}
              calls={stepCalls}
              onClose={() => setSelectedId(null)}
            />
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}

function StepDrawer({
  step,
  thoughts,
  calls,
  onClose,
}: {
  step: Step;
  thoughts: Array<{ step_id?: string; agent?: string; text: string; ts: number }>;
  calls: Array<{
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
  onClose: () => void;
}) {
  return (
    <motion.aside
      initial={{ x: 32, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      exit={{ x: 24, opacity: 0 }}
      transition={{ duration: 0.22, ease: [0.22, 0.61, 0.36, 1] }}
      className="absolute top-3 right-3 bottom-3 w-[min(420px,90%)] card hairline shadow-rune flex flex-col overflow-hidden"
    >
      <div className="px-5 py-4 hairline-bottom flex items-start gap-3">
        <div className="flex-1 min-w-0">
          <div className="font-mono text-[10px] uppercase tracking-[0.24em] opacity-55">
            step · {step.id.slice(-8)}
          </div>
          <div className="font-display text-[15px] tracking-[0.06em] truncate mt-0.5">
            {step.title}
          </div>
          <div className="mt-2 flex items-center gap-2 flex-wrap">
            <span className="badge" data-tone={
              step.status === "succeeded" ? "jin" :
              step.status === "running" ? "yu" :
              step.status === "failed" ? "zhu" : "yin"
            }>
              <span className="dot" />
              {step.status}
            </span>
            <span className="badge" data-tone="yin">
              <span className="dot" />
              {step.kind}
            </span>
            {step.agent_role && (
              <span className="badge" data-tone="dim">
                <span className="dot" />
                {step.agent_role}
              </span>
            )}
          </div>
        </div>
        <button
          onClick={onClose}
          aria-label="close"
          className="opacity-60 hover:opacity-100 hover:text-[color:var(--jin)] transition-colors"
        >
          <X size={16} />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-4 flex flex-col gap-5">
        {step.rationale && (
          <DrawerSection title="rationale">
            <p className="text-[12.5px] leading-relaxed opacity-80">
              {step.rationale}
            </p>
          </DrawerSection>
        )}

        {step.suggested_tools?.length > 0 && (
          <DrawerSection title="suggested tools">
            <div className="flex flex-wrap gap-2">
              {step.suggested_tools.map((t) => (
                <span
                  key={t}
                  className="text-[10.5px] uppercase tracking-[0.18em] font-mono px-2 py-1 rounded border border-[color:var(--line)] opacity-80"
                >
                  {t}
                </span>
              ))}
            </div>
          </DrawerSection>
        )}

        <DrawerSection title={`thoughts · ${thoughts.length}`}>
          {thoughts.length === 0 ? (
            <div className="text-[12px] opacity-50 font-mono">无</div>
          ) : (
            <ul className="flex flex-col gap-2">
              {thoughts.slice(-12).map((t, i) => (
                <li
                  key={i}
                  className="text-[12px] leading-relaxed border-l-2 border-[color:var(--yu)]/45 pl-3 py-1 opacity-90"
                >
                  <div className="opacity-50 text-[10px] font-mono uppercase tracking-[0.16em] mb-0.5">
                    {t.agent ?? "agent"} · {new Date(t.ts * 1000).toLocaleTimeString()}
                  </div>
                  {t.text}
                </li>
              ))}
            </ul>
          )}
        </DrawerSection>

        <DrawerSection title={`tool calls · ${calls.length}`}>
          {calls.length === 0 ? (
            <div className="text-[12px] opacity-50 font-mono">无</div>
          ) : (
            <ul className="flex flex-col gap-2">
              {calls.slice(-10).map((c) => (
                <li
                  key={c.id}
                  className="seal px-3 py-2 text-[11.5px] font-mono"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[color:var(--jin)]">{c.tool}</span>
                    <span
                      className="badge"
                      data-tone={c.ok === undefined ? "yu" : c.ok ? "jin" : "zhu"}
                    >
                      <span className="dot" />
                      {c.ok === undefined ? "running" : c.ok ? "ok" : "fail"}
                    </span>
                  </div>
                  {c.args && (
                    <pre className="mt-1.5 text-[11px] opacity-75 max-h-24 overflow-auto whitespace-pre-wrap break-words">
                      {JSON.stringify(c.args, null, 2)}
                    </pre>
                  )}
                  {c.stdout && (
                    <pre className="mt-1.5 text-[11px] opacity-75 max-h-24 overflow-auto whitespace-pre-wrap break-words">
                      {c.stdout.slice(0, 800)}
                    </pre>
                  )}
                </li>
              ))}
            </ul>
          )}
        </DrawerSection>

        {step.output_summary && (
          <DrawerSection title="output">
            <p className="text-[12px] opacity-80 leading-relaxed whitespace-pre-wrap">
              {step.output_summary}
            </p>
          </DrawerSection>
        )}
      </div>
    </motion.aside>
  );
}

function DrawerSection({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="flex flex-col gap-2">
      <div className="text-[10px] uppercase tracking-[0.28em] font-mono opacity-55">
        {title}
      </div>
      <div>{children}</div>
    </section>
  );
}
