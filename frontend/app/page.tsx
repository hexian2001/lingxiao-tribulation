"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { api } from "@/lib/api";
import type { InfoResponse, RunRecord } from "@/lib/types";
import RunCreateDialog from "@/components/RunCreateDialog";
import RuneIcon from "@/components/RuneIcon";

function HeavenlyCompass() {
  // 周天罗盘：三层旋转 + 八卦标记 + 中央金丹
  return (
    <svg
      viewBox="0 0 360 360"
      role="img"
      aria-label="周天罗盘"
      className="w-full h-full"
    >
      {/* 外环刻度（自转） */}
      <g className="compass-spin">
        <circle cx="180" cy="180" r="170" fill="none" stroke="rgba(245,198,107,0.35)" strokeWidth="0.6" />
        {Array.from({ length: 72 }).map((_, i) => {
          const a = (i * 5 * Math.PI) / 180;
          const long = i % 6 === 0;
          const r1 = 170;
          const r2 = long ? 162 : 166;
          const x1 = 180 + Math.cos(a) * r1;
          const y1 = 180 + Math.sin(a) * r1;
          const x2 = 180 + Math.cos(a) * r2;
          const y2 = 180 + Math.sin(a) * r2;
          return (
            <line
              key={i}
              x1={x1}
              y1={y1}
              x2={x2}
              y2={y2}
              stroke={long ? "rgba(245,198,107,0.65)" : "rgba(203,213,245,0.30)"}
              strokeWidth={long ? 1.0 : 0.5}
            />
          );
        })}
      </g>

      {/* 八卦层（缓慢逆转） */}
      <g className="compass-counter">
        <circle cx="180" cy="180" r="138" fill="none" stroke="rgba(126,226,196,0.30)" strokeWidth="0.6" />
        {["乾","兑","离","震","巽","坎","艮","坤"].map((g, i) => {
          const a = (i * 45 - 90) * (Math.PI / 180);
          const x = 180 + Math.cos(a) * 138;
          const y = 180 + Math.sin(a) * 138;
          return (
            <g key={g} transform={`translate(${x} ${y})`}>
              <circle r="14" fill="rgba(3,6,13,0.85)" stroke="rgba(126,226,196,0.5)" strokeWidth="0.6" />
              <text
                textAnchor="middle"
                dominantBaseline="central"
                style={{ fontFamily: "var(--font-display)", fontSize: 12, letterSpacing: "0.08em", fill: "var(--yu)" }}
              >
                {g}
              </text>
            </g>
          );
        })}
      </g>

      {/* 中环：星位（静） */}
      <g>
        <circle cx="180" cy="180" r="100" fill="none" stroke="rgba(203,213,245,0.22)" strokeWidth="0.6" />
        {Array.from({ length: 28 }).map((_, i) => {
          const a = (i * (360 / 28) - 90) * (Math.PI / 180);
          const x = 180 + Math.cos(a) * 100;
          const y = 180 + Math.sin(a) * 100;
          return <circle key={i} cx={x} cy={y} r={i % 7 === 0 ? 1.6 : 0.9} fill="rgba(245,198,107,0.7)" />;
        })}
      </g>

      {/* 中央金丹 */}
      <g>
        <circle cx="180" cy="180" r="62" fill="rgba(245,198,107,0.05)" stroke="rgba(245,198,107,0.55)" strokeWidth="0.8" />
        <circle cx="180" cy="180" r="42" fill="rgba(126,226,196,0.04)" stroke="rgba(126,226,196,0.45)" strokeWidth="0.6" />
        <circle cx="180" cy="180" r="14" fill="var(--jin)" opacity="0.85">
          <animate attributeName="opacity" values="0.65;1;0.65" dur="3s" repeatCount="indefinite" />
        </circle>
        <circle cx="180" cy="180" r="32" fill="none" stroke="rgba(245,198,107,0.35)" strokeWidth="0.6" strokeDasharray="2 6" />
        <text
          x="180"
          y="186"
          textAnchor="middle"
          style={{ fontFamily: "var(--font-display)", fontSize: 12, letterSpacing: "0.32em", fill: "var(--xuan)" }}
        >
          凌霄
        </text>
      </g>

      {/* 八条剑芒（细金线） */}
      <g opacity="0.55">
        {Array.from({ length: 8 }).map((_, i) => {
          const a = (i * 45 + 22.5) * (Math.PI / 180);
          const x1 = 180 + Math.cos(a) * 64;
          const y1 = 180 + Math.sin(a) * 64;
          const x2 = 180 + Math.cos(a) * 156;
          const y2 = 180 + Math.sin(a) * 156;
          return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="rgba(245,198,107,0.35)" strokeWidth="0.6" />;
        })}
      </g>
    </svg>
  );
}

function statusTone(s: RunRecord["status"]) {
  if (s === "succeeded") return "jin";
  if (s === "running" || s === "queued") return "yu";
  if (s === "failed" || s === "cancelled") return "zhu";
  return "yin";
}

function fmtDur(rec: RunRecord) {
  const a = rec.started_at ?? 0;
  const b = rec.ended_at ?? Date.now() / 1000;
  const s = Math.max(0, Math.floor(b - a));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}m${String(r).padStart(2, "0")}s`;
}

export default function DashboardPage() {
  const [runs, setRuns] = useState<RunRecord[]>([]);
  const [info, setInfo] = useState<InfoResponse | null>(null);
  const [open, setOpen] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const [r, i] = await Promise.all([api.listRuns(), api.info()]);
        if (cancelled) return;
        setRuns(r ?? []);
        setInfo(i);
        setErr(null);
      } catch {
        if (!cancelled) setErr("后端未连接 · 仅展示骨架");
      }
    };
    load();
    const t = setInterval(load, 6000);
    return () => {
      cancelled = true;
      clearInterval(t);
    };
  }, []);

  const stats = useMemo(() => {
    const totalFlags = runs.reduce((acc, r) => acc + (r.flags?.length ?? 0), 0);
    const finished = runs.filter((r) => r.status === "succeeded" || r.status === "failed");
    const avg =
      finished.length === 0
        ? null
        : finished.reduce((a, r) => {
            const sc = (r.score as { total?: number } | null | undefined)?.total;
            return a + (typeof sc === "number" ? sc : r.flags?.length ? 1 : 0);
          }, 0) / finished.length;
    return {
      total: runs.length,
      flags: totalFlags,
      avg: avg === null ? "—" : avg.toFixed(2),
      bench: info ? Object.keys(info.bench_ports ?? {}).length : 0,
    };
  }, [runs, info]);

  const recent = runs.slice(0, 5);

  return (
    <div className="rise-in flex flex-col gap-10">
      {/* HERO */}
      <section className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(360px,420px)] gap-8 items-stretch">
        <div className="card hairline p-7 md:p-9 flex flex-col gap-6 justify-between">
          <div className="flex flex-col gap-3">
            <div className="title-rule text-[color:var(--jin)]">
              <span className="font-display text-[12px] uppercase tracking-[0.42em]">
                灵 台
              </span>
            </div>
            <h1 className="font-display text-[34px] md:text-[44px] leading-[1.05] tracking-[0.04em] text-[color:var(--yin)]">
              玄夜既深，<br />
              <span className="text-[color:var(--jin)]">罗盘</span>{" "}
              自转，
              <span className="text-[color:var(--yu)]"> 剑气</span> 未收。
            </h1>
            <p className="max-w-[60ch] text-[13.5px] leading-relaxed text-[color:var(--yin)]/75">
              凌霄是一座由 LLM 驱动的渡劫核心。它在 DAG 上推演每一步攻势，
              将 facts 与 intents 沉于丹炉，再以剑气勘破靶场。
              {err && (
                <span className="ml-2 text-[12px] text-[color:var(--zhu)]/85 font-mono">
                  ({err})
                </span>
              )}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              onClick={() => setOpen(true)}
              className="group relative inline-flex items-center gap-3 px-5 py-3 border border-[color:var(--jin)]/55 rounded-md text-[color:var(--jin)] font-display tracking-[0.32em] text-[13px] hover:bg-[color:var(--jin)]/10 transition-colors"
            >
              <span
                aria-hidden
                className="w-1.5 h-1.5 rounded-full"
                style={{ background: "var(--jin)", boxShadow: "0 0 10px var(--jin)" }}
              />
              开 炉
              <span className="font-mono uppercase tracking-[0.22em] text-[10px] opacity-65 ml-1">
                forge run
              </span>
            </button>
            <Link
              href="/benchmarks"
              className="inline-flex items-center gap-2 px-4 py-3 text-[12px] uppercase tracking-[0.22em] font-mono opacity-75 hover:opacity-100 hover:text-[color:var(--yu)] transition-colors"
            >
              <RuneIcon name="benchmarks" size={14} tone="yu" />
              试剑场
            </Link>
            <Link
              href="/runs"
              className="inline-flex items-center gap-2 px-4 py-3 text-[12px] uppercase tracking-[0.22em] font-mono opacity-75 hover:opacity-100 transition-colors"
            >
              <RuneIcon name="runs" size={14} tone="yin" />
              道藏
            </Link>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <Stat label="总劫" hint="runs" value={stats.total} tone="yin" />
            <Stat label="夺丹" hint="flags" value={stats.flags} tone="jin" />
            <Stat label="均分" hint="avg score" value={stats.avg} tone="yu" />
            <Stat label="靶位" hint="bench" value={stats.bench} tone="yin" />
          </div>
        </div>

        <div className="card hairline relative overflow-hidden flex items-center justify-center min-h-[360px] aspect-square lg:aspect-auto">
          <div className="absolute inset-0 pointer-events-none" style={{
            background:
              "radial-gradient(closest-side, rgba(245,198,107,0.10), transparent 70%)",
          }} />
          <div className="relative w-[88%] aspect-square">
            <HeavenlyCompass />
          </div>
          <div className="absolute bottom-3 right-4 font-mono text-[10px] uppercase tracking-[0.28em] opacity-55">
            heavenly compass · 0x{Math.floor(stats.total).toString(16).padStart(4, "0")}
          </div>
        </div>
      </section>

      {/* 最近 runs */}
      <section className="flex flex-col gap-4">
        <div className="flex items-end justify-between">
          <div>
            <div className="title-rule text-[color:var(--jin)]">
              <span className="font-display text-[12px] uppercase tracking-[0.42em]">最近五劫</span>
            </div>
            <h2 className="mt-2 font-display text-[20px] tracking-[0.08em]">recent runs</h2>
          </div>
          <Link
            href="/runs"
            className="text-[11px] uppercase tracking-[0.24em] font-mono opacity-65 hover:opacity-100 hover:text-[color:var(--jin)] transition-colors"
          >
            view all →
          </Link>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {recent.length === 0 && (
            <div className="card hairline p-6 text-[13px] opacity-65 col-span-full">
              空空如也。点击「开炉」起一场新的渡劫。
            </div>
          )}
          {recent.map((r, i) => (
            <motion.div
              key={r.id}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: Math.min(i * 0.04, 0.2), duration: 0.24, ease: [0.22, 0.61, 0.36, 1] }}
            >
              <Link
                href={`/runs/${r.id}/dag`}
                className="card hairline p-5 flex flex-col gap-3 hover:border-[color:var(--jin)]/45 transition-colors group block"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="badge" data-tone={statusTone(r.status)}>
                    <span className="dot" />
                    {r.status}
                  </span>
                  <span className="font-mono text-[10px] opacity-55 tracking-[0.18em]">
                    {fmtDur(r)}
                  </span>
                </div>
                <div className="font-display text-[15px] tracking-[0.04em] line-clamp-2 group-hover:text-[color:var(--jin)] transition-colors">
                  {r.goal}
                </div>
                <div className="font-mono text-[11.5px] opacity-65 truncate">
                  {r.target}
                </div>
                <div className="flex items-center gap-3 mt-1 text-[10.5px] font-mono uppercase tracking-[0.18em] opacity-65">
                  <span>id {r.id.slice(-6)}</span>
                  {r.flags?.length ? (
                    <span className="text-[color:var(--jin)]">
                      · {r.flags.length} flag{r.flags.length > 1 ? "s" : ""}
                    </span>
                  ) : null}
                </div>
              </Link>
            </motion.div>
          ))}
        </div>
      </section>

      <RunCreateDialog open={open} onClose={() => setOpen(false)} />
    </div>
  );
}

function Stat({
  label,
  hint,
  value,
  tone,
}: {
  label: string;
  hint: string;
  value: number | string;
  tone: "yu" | "jin" | "zhu" | "yin";
}) {
  const color = tone === "yin" ? "var(--yin)" : `var(--${tone})`;
  return (
    <div className="seal px-4 py-3 flex flex-col gap-1">
      <div className="text-[10px] uppercase tracking-[0.28em] font-mono opacity-55">
        {hint}
      </div>
      <div className="flex items-baseline gap-2">
        <span className="font-display text-[26px] leading-none" style={{ color }}>
          {value}
        </span>
        <span className="font-display text-[11px] tracking-[0.18em] opacity-70">
          {label}
        </span>
      </div>
    </div>
  );
}
