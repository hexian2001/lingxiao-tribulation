"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowLeft } from "lucide-react";

import { api } from "@/lib/api";
import { useRunSocket } from "@/lib/ws";
import { useStore } from "@/lib/store";
import type { Fact, FactKind, Intent } from "@/lib/types";
import FactCard from "@/components/FactCard";
import RuneIcon from "@/components/RuneIcon";

const KIND_ORDER: FactKind[] = [
  "flag",
  "vuln",
  "credential",
  "surface",
  "target",
  "note",
  "error",
];

const KIND_LABEL: Record<FactKind, { zh: string; en: string }> = {
  flag:       { zh: "丹", en: "flag" },
  vuln:       { zh: "瑕", en: "vulnerability" },
  credential: { zh: "符", en: "credential" },
  surface:    { zh: "面", en: "surface" },
  target:     { zh: "靶", en: "target" },
  note:       { zh: "注", en: "note" },
  error:      { zh: "蚀", en: "error" },
};

function ts(t: number) {
  try {
    return new Date(t * 1000).toLocaleTimeString();
  } catch {
    return "";
  }
}

export default function BlackboardPage({
  params,
}: {
  params: { id: string };
}) {
  const runId = params.id;
  const slice = useStore((s) => s.current[runId]);
  const hydrate = useStore((s) => s.hydrate);
  const applyEvent = useStore((s) => s.applyEvent);

  const [err, setErr] = useState<string | null>(null);
  const [activeKind, setActiveKind] = useState<FactKind | "all">("all");
  const [expandedId, setExpandedId] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .getRun(runId)
      .then((snap) => !cancelled && hydrate(snap))
      .catch(() => !cancelled && setErr("无法获取 run 快照"));
  }, [runId, hydrate]);

  const { status: wsStatus } = useRunSocket(runId, {
    onEvent: (e) => applyEvent(e),
  });

  const facts: Fact[] = slice?.facts ?? [];
  const intents: Intent[] = slice?.intents ?? [];
  const record = slice?.record;

  const grouped = useMemo(() => {
    const m = new Map<FactKind, Fact[]>();
    for (const k of KIND_ORDER) m.set(k, []);
    for (const f of facts) {
      const arr = m.get(f.kind) ?? [];
      arr.push(f);
      m.set(f.kind, arr);
    }
    for (const arr of m.values()) {
      arr.sort((a, b) => b.created_at - a.created_at);
    }
    return m;
  }, [facts]);

  const visibleKinds = useMemo(() => {
    if (activeKind === "all") return KIND_ORDER.filter((k) => (grouped.get(k)?.length ?? 0) > 0);
    return [activeKind];
  }, [activeKind, grouped]);

  const totalCount = facts.length;
  const flagCount = grouped.get("flag")?.length ?? 0;

  return (
    <div className="rise-in flex flex-col gap-6">
      <header className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <Link
            href="/runs"
            className="inline-flex items-center gap-2 text-[11px] uppercase tracking-[0.24em] font-mono opacity-65 hover:opacity-100 hover:text-[color:var(--jin)] transition-colors"
          >
            <ArrowLeft size={12} /> back
          </Link>
          <div className="title-rule mt-2 text-[color:var(--jin)]">
            <span className="font-display text-[12px] uppercase tracking-[0.42em]">丹 炉</span>
          </div>
          <h1 className="mt-1 font-display text-[22px] tracking-[0.06em] truncate max-w-[60ch]">
            {record?.goal ?? `run · ${runId.slice(-8)}`}
          </h1>
          <div className="mt-1 flex items-center gap-3 text-[11px] font-mono uppercase tracking-[0.18em] opacity-65">
            <span>id {runId.slice(-10)}</span>
            <span className="opacity-40">·</span>
            <span>facts {totalCount}</span>
            <span className="opacity-40">·</span>
            <span>intents {intents.length}</span>
            {flagCount > 0 && (
              <>
                <span className="opacity-40">·</span>
                <span className="text-[color:var(--jin)]">flags {flagCount}</span>
              </>
            )}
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
            href={`/runs/${runId}/dag`}
            className="inline-flex items-center gap-2 px-3 py-2 text-[11px] uppercase tracking-[0.22em] font-mono opacity-80 hover:opacity-100 hover:text-[color:var(--jin)] transition-colors"
          >
            <RuneIcon name="recon" size={14} tone="yu" />
            天衍图
          </Link>
        </div>
      </header>

      {err && (
        <div className="text-[12px] font-mono text-[color:var(--zhu)]/85 border border-[color:var(--zhu)]/40 bg-[color:var(--ink)] rounded px-3 py-2">
          {err}
        </div>
      )}

      {/* kind 分栏 tab */}
      <div className="flex items-center gap-2 flex-wrap">
        <KindTab
          active={activeKind === "all"}
          onClick={() => setActiveKind("all")}
          label="全部"
          hint="all"
          count={totalCount}
        />
        {KIND_ORDER.map((k) => {
          const c = grouped.get(k)?.length ?? 0;
          if (c === 0 && activeKind !== k) return null;
          return (
            <KindTab
              key={k}
              active={activeKind === k}
              onClick={() => setActiveKind(k)}
              label={KIND_LABEL[k].zh}
              hint={KIND_LABEL[k].en}
              count={c}
            />
          );
        })}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_320px] gap-6">
        <div className="flex flex-col gap-6">
          {visibleKinds.length === 0 && (
            <div className="card hairline p-8 text-[13px] opacity-65 text-center">
              丹炉空寂。等待 fact 写入…
            </div>
          )}
          {visibleKinds.map((k) => {
            const list = grouped.get(k) ?? [];
            if (list.length === 0) return null;
            return (
              <section key={k} className="flex flex-col gap-3">
                <div className="flex items-end justify-between">
                  <div className="flex items-baseline gap-3">
                    <span
                      className="font-display text-[18px] tracking-[0.18em]"
                      style={{
                        color:
                          k === "flag" || k === "credential" ? "var(--jin)" :
                          k === "vuln" || k === "error" ? "var(--zhu)" :
                          k === "note" ? "var(--yu)" : "var(--yin)",
                      }}
                    >
                      {KIND_LABEL[k].zh}
                    </span>
                    <span className="font-mono text-[10.5px] uppercase tracking-[0.24em] opacity-55">
                      {KIND_LABEL[k].en} · {list.length}
                    </span>
                  </div>
                </div>
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                  {list.map((f, i) => (
                    <FactCard
                      key={f.id}
                      fact={f}
                      index={i}
                      expanded={expandedId === f.id}
                      onToggle={() =>
                        setExpandedId(expandedId === f.id ? null : f.id)
                      }
                    />
                  ))}
                </div>
              </section>
            );
          })}
        </div>

        {/* intents 时间线 */}
        <aside className="card hairline p-5 flex flex-col gap-3 h-fit sticky top-20">
          <div className="flex items-baseline justify-between gap-2">
            <div>
              <div className="font-display text-[16px] tracking-[0.18em]">意</div>
              <div className="font-mono text-[10px] uppercase tracking-[0.24em] opacity-55">
                intents · {intents.length}
              </div>
            </div>
            <span className="font-mono text-[10px] opacity-55 uppercase tracking-[0.18em]">
              探索 · timeline
            </span>
          </div>
          <div className="gold-line opacity-50" />
          <ul className="flex flex-col gap-2 max-h-[60vh] overflow-y-auto pr-1">
            {intents.length === 0 && (
              <li className="text-[12px] opacity-55 font-mono">尚无 intent</li>
            )}
            {intents
              .slice()
              .sort((a, b) => b.created_at - a.created_at)
              .map((it, i) => (
                <motion.li
                  key={it.id}
                  initial={{ opacity: 0, x: 6 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: Math.min(i * 0.02, 0.2), duration: 0.2 }}
                  className="border-l-2 border-[color:var(--yu)]/40 pl-3 py-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-display text-[12.5px] tracking-[0.04em] truncate">
                      {it.title}
                    </span>
                    <span
                      className="badge"
                      data-tone={
                        it.priority <= 3 ? "jin" :
                        it.priority <= 6 ? "yu" : "dim"
                      }
                      title={`priority ${it.priority}`}
                    >
                      <span className="dot" />
                      p{it.priority}
                    </span>
                  </div>
                  <p className="text-[11.5px] opacity-70 leading-relaxed mt-1 line-clamp-2">
                    {it.content}
                  </p>
                  <div className="text-[10px] font-mono opacity-45 mt-1">
                    {ts(it.created_at)}
                    {it.resolved && (
                      <span className="ml-2 text-[color:var(--jin)]">resolved</span>
                    )}
                  </div>
                </motion.li>
              ))}
          </ul>
        </aside>
      </div>
    </div>
  );
}

function KindTab({
  active,
  onClick,
  label,
  hint,
  count,
}: {
  active: boolean;
  onClick: () => void;
  label: string;
  hint: string;
  count: number;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={
        "group relative px-3.5 py-2 rounded-md border transition-colors flex items-center gap-2 " +
        (active
          ? "border-[color:var(--jin)]/60 text-[color:var(--jin)] bg-[color:var(--jin)]/8"
          : "border-[color:var(--line)] text-[color:var(--yin)]/75 hover:text-[color:var(--yin)] hover:border-[color:var(--line-strong)]")
      }
    >
      <span className="font-display text-[13px] tracking-[0.16em]">{label}</span>
      <span className="font-mono text-[10px] uppercase tracking-[0.18em] opacity-65">
        {hint}
      </span>
      <span className="font-mono text-[10px] opacity-70">· {count}</span>
    </button>
  );
}
