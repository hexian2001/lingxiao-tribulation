"use client";
import { Handle, Position, type NodeProps } from "reactflow";
import { clsx } from "clsx";
import RuneIcon, { type RuneName } from "./RuneIcon";
import type { Step, StepKind, StepStatus } from "@/lib/types";

export interface DagNodeData {
  step: Step;
  selected?: boolean;
}

const kindRune: Record<StepKind, RuneName> = {
  recon: "recon",
  enumerate: "enumerate",
  exploit: "exploit",
  post: "exploit",
  report: "report",
};

const statusMeta: Record<
  StepStatus,
  {
    tone: "yu" | "jin" | "zhu" | "yin";
    badge: "yu" | "jin" | "zhu" | "yin" | "dim";
    label: string;
    halo: string;
    border: string;
  }
> = {
  pending:    { tone: "yin", badge: "yin", label: "PEND",  halo: "",          border: "rgba(203,213,245,0.28)" },
  ready:      { tone: "yin", badge: "yin", label: "READY", halo: "",          border: "rgba(203,213,245,0.55)" },
  running:    { tone: "yu",  badge: "yu",  label: "RUN",   halo: "pulse-yu",  border: "rgba(126,226,196,0.85)" },
  succeeded:  { tone: "jin", badge: "jin", label: "OK",    halo: "halo-jin",  border: "rgba(245,198,107,0.85)" },
  failed:     { tone: "zhu", badge: "zhu", label: "FAIL",  halo: "broken-zhu", border: "rgba(232,85,109,0.85)" },
  skipped:    { tone: "yin", badge: "dim", label: "SKIP",  halo: "",          border: "rgba(203,213,245,0.18)" },
};

/** 八卦六边形 → 节点形状 */
function HexFrame({ borderColor }: { borderColor: string }) {
  return (
    <svg
      className="absolute inset-0 w-full h-full pointer-events-none"
      viewBox="0 0 200 96"
      preserveAspectRatio="none"
      aria-hidden
    >
      <polygon
        points="14,4 186,4 196,48 186,92 14,92 4,48"
        fill="rgba(10,16,32,0.92)"
        stroke={borderColor}
        strokeWidth="1.2"
      />
      <polygon
        points="22,12 178,12 188,48 178,84 22,84 12,48"
        fill="none"
        stroke="rgba(245,198,107,0.18)"
        strokeWidth="0.6"
      />
    </svg>
  );
}

export default function DagNode(props: NodeProps<DagNodeData>) {
  const { data, selected } = props;
  const step = data.step;
  const meta = statusMeta[step.status] ?? statusMeta.pending;
  const rune = kindRune[step.kind] ?? "exploit";

  return (
    <div
      className={clsx(
        "relative w-[220px] h-[96px] rounded-[14px] transition-all",
        meta.halo,
        selected && "ring-1 ring-[color:var(--jin)]/70",
      )}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!w-2 !h-2 !bg-[color:var(--yu)] !border-0"
      />
      <Handle
        type="source"
        position={Position.Right}
        className="!w-2 !h-2 !bg-[color:var(--jin)] !border-0"
      />

      <HexFrame borderColor={meta.border} />

      <div className="relative z-10 px-4 py-2.5 h-full flex flex-col justify-between">
        <div className="flex items-center gap-2 min-w-0">
          <RuneIcon name={rune} size={16} tone={meta.tone} />
          <span className="font-mono text-[10px] uppercase tracking-[0.22em] opacity-65 truncate">
            {step.kind}
          </span>
          <span
            className="ml-auto badge"
            data-tone={meta.badge}
            title={step.status}
          >
            <span className="dot" />
            {meta.label}
          </span>
        </div>

        <div
          className="font-display text-[13px] tracking-[0.04em] leading-tight line-clamp-2"
          style={{ color: meta.tone === "yin" ? "var(--yin)" : `var(--${meta.tone})` }}
          title={step.title}
        >
          {step.title || "(untitled step)"}
        </div>

        <div className="flex items-center gap-3 text-[10px] font-mono opacity-55">
          <span title="visits / TDI">
            v{step.visits}·d{(step.difficulty ?? 0).toFixed(2)}
          </span>
          {step.suggested_tools?.[0] && (
            <span className="truncate">{step.suggested_tools[0]}</span>
          )}
        </div>
      </div>
    </div>
  );
}
