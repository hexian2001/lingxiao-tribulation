"use client";
import { motion } from "framer-motion";
import { clsx } from "clsx";
import type { Fact, FactKind } from "@/lib/types";

const kindMeta: Record<
  FactKind,
  { label: string; tone: "yu" | "jin" | "zhu" | "yin" }
> = {
  target:     { label: "靶",   tone: "yin" },
  surface:    { label: "面",   tone: "yin" },
  vuln:       { label: "瑕",   tone: "zhu" },
  credential: { label: "符",   tone: "jin" },
  flag:       { label: "丹",   tone: "jin" },
  note:       { label: "注",   tone: "yu" },
  error:      { label: "蚀",   tone: "zhu" },
};

const confTone: Record<string, "yu" | "jin" | "yin" | "dim"> = {
  confirmed: "jin",
  likely: "yu",
  tentative: "yin",
};

function fmtTs(ts: number) {
  try {
    return new Date(ts * 1000).toLocaleTimeString();
  } catch {
    return "";
  }
}

interface Props {
  fact: Fact;
  expanded?: boolean;
  onToggle?: () => void;
  index?: number;
}

export default function FactCard({ fact, expanded = false, onToggle, index = 0 }: Props) {
  const meta = kindMeta[fact.kind] ?? { label: "·", tone: "yin" as const };
  const isFlag = fact.kind === "flag";

  return (
    <motion.article
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.22, delay: Math.min(index * 0.02, 0.2), ease: [0.22, 0.61, 0.36, 1] }}
      className={clsx(
        "seal p-4 cursor-default",
        isFlag && "halo-jin",
      )}
      onClick={onToggle}
    >
      <header className="flex items-start gap-3">
        <span
          aria-hidden
          className="mt-0.5 w-7 h-7 shrink-0 rounded-md border border-[color:var(--line)] flex items-center justify-center font-display text-[13px]"
          style={{
            color: `var(--${meta.tone === "yin" ? "yin" : meta.tone})`,
            background: "rgba(255,255,255,0.02)",
          }}
        >
          {meta.label}
        </span>

        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            <h3 className="font-display text-[14px] tracking-[0.06em] truncate">
              {fact.title}
            </h3>
            <span
              className="badge"
              data-tone={confTone[fact.confidence] ?? "yin"}
              title={`confidence: ${fact.confidence}`}
            >
              <span className="dot" />
              {fact.confidence}
            </span>
          </div>
          <p className="mt-1.5 text-[12.5px] leading-relaxed text-[color:var(--yin)]/85 break-words font-mono">
            {fact.content || <span className="opacity-50">（无内容）</span>}
          </p>
        </div>

        <div className="text-right shrink-0">
          <div className="text-[10px] uppercase tracking-[0.22em] font-mono opacity-50">
            {fact.kind}
          </div>
          <div className="text-[10px] font-mono opacity-50 mt-0.5">{fmtTs(fact.created_at)}</div>
        </div>
      </header>

      {(fact.tags?.length ?? 0) > 0 && (
        <div className="mt-3 flex items-center gap-1.5 flex-wrap">
          {fact.tags.map((t) => (
            <span
              key={t}
              className="text-[10px] uppercase tracking-[0.18em] font-mono px-2 py-0.5 rounded-full border border-[color:var(--line)] opacity-70"
            >
              {t}
            </span>
          ))}
        </div>
      )}

      {expanded && (fact.evidence?.length ?? 0) > 0 && (
        <div className="mt-3 pt-3 border-t border-[color:var(--line)]">
          <div className="text-[10px] uppercase tracking-[0.22em] font-mono opacity-55 mb-2">
            evidence · {fact.evidence.length}
          </div>
          <ul className="flex flex-col gap-1.5">
            {fact.evidence.map((ev, i) => (
              <li
                key={i}
                className="text-[11px] font-mono bg-[color:var(--xuan)]/60 border border-[color:var(--line)] rounded px-2 py-1.5 max-h-32 overflow-auto whitespace-pre-wrap break-words"
              >
                {JSON.stringify(ev, null, 2)}
              </li>
            ))}
          </ul>
        </div>
      )}
    </motion.article>
  );
}
