"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { api } from "@/lib/api";
import type { RunRecord } from "@/lib/types";
import RunCreateDialog from "@/components/RunCreateDialog";
import RuneIcon from "@/components/RuneIcon";

function statusTone(s: RunRecord["status"]) {
  if (s === "succeeded") return "jin";
  if (s === "running" || s === "queued") return "yu";
  if (s === "failed" || s === "cancelled") return "zhu";
  return "yin";
}

function dur(rec: RunRecord) {
  const a = rec.started_at ?? 0;
  const b = rec.ended_at ?? Date.now() / 1000;
  const s = Math.max(0, Math.floor(b - a));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}m${String(r).padStart(2, "0")}s`;
}

function ts(t?: number | null) {
  if (!t) return "—";
  try {
    return new Date(t * 1000).toLocaleString();
  } catch {
    return String(t);
  }
}

export default function RunsPage() {
  const [runs, setRuns] = useState<RunRecord[]>([]);
  const [open, setOpen] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const r = await api.listRuns();
        if (!cancelled) {
          setRuns(r ?? []);
          setErr(null);
        }
      } catch {
        if (!cancelled) setErr("无法连接后端");
      }
    };
    load();
    const t = setInterval(load, 4500);
    return () => {
      cancelled = true;
      clearInterval(t);
    };
  }, []);

  return (
    <div className="rise-in flex flex-col gap-6">
      <header className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <div className="title-rule text-[color:var(--jin)]">
            <span className="font-display text-[12px] uppercase tracking-[0.42em]">道 藏</span>
          </div>
          <h1 className="mt-2 font-display text-[28px] tracking-[0.06em]">runs</h1>
          <p className="mt-1 text-[13px] opacity-70">
            历劫归藏：所有跑过的 run 在此入册。{err && (
              <span className="ml-2 text-[12px] text-[color:var(--zhu)]/80 font-mono">({err})</span>
            )}
          </p>
        </div>
        <button
          onClick={() => setOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2.5 border border-[color:var(--jin)]/55 rounded-md text-[color:var(--jin)] text-[12px] uppercase tracking-[0.24em] font-mono hover:bg-[color:var(--jin)]/10 transition-colors"
        >
          <span
            aria-hidden
            className="w-1.5 h-1.5 rounded-full"
            style={{ background: "var(--jin)", boxShadow: "0 0 8px var(--jin)" }}
          />
          开炉
        </button>
      </header>

      <div className="card hairline overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-[13px] font-mono">
            <thead>
              <tr className="text-[10.5px] uppercase tracking-[0.24em] opacity-60">
                <th className="text-left px-5 py-3 font-medium">id</th>
                <th className="text-left px-5 py-3 font-medium">goal</th>
                <th className="text-left px-5 py-3 font-medium">target</th>
                <th className="text-left px-5 py-3 font-medium">status</th>
                <th className="text-left px-5 py-3 font-medium">flags</th>
                <th className="text-left px-5 py-3 font-medium">score</th>
                <th className="text-left px-5 py-3 font-medium">dur</th>
                <th className="text-left px-5 py-3 font-medium">started</th>
                <th className="text-right px-5 py-3 font-medium">查看</th>
              </tr>
            </thead>
            <tbody>
              {runs.length === 0 && (
                <tr>
                  <td colSpan={9} className="px-5 py-12 text-center opacity-60">
                    尚未结劫。
                  </td>
                </tr>
              )}
              {runs.map((r, i) => {
                const score = (r.score as { total?: number } | null | undefined)?.total;
                return (
                  <motion.tr
                    key={r.id}
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    transition={{ delay: Math.min(i * 0.02, 0.2), duration: 0.18 }}
                    className="border-t border-[color:var(--line)] hover:bg-white/3 transition-colors"
                  >
                    <td className="px-5 py-3 opacity-80">{r.id.slice(-8)}</td>
                    <td className="px-5 py-3 max-w-[280px]">
                      <div className="font-display text-[13px] tracking-[0.04em] truncate" title={r.goal}>
                        {r.goal}
                      </div>
                    </td>
                    <td className="px-5 py-3 opacity-75 truncate max-w-[220px]" title={r.target}>
                      {r.target}
                    </td>
                    <td className="px-5 py-3">
                      <span className="badge" data-tone={statusTone(r.status)}>
                        <span className="dot" />
                        {r.status}
                      </span>
                    </td>
                    <td className="px-5 py-3">
                      {r.flags?.length ? (
                        <span className="text-[color:var(--jin)]">{r.flags.length}</span>
                      ) : (
                        <span className="opacity-45">0</span>
                      )}
                    </td>
                    <td className="px-5 py-3">
                      {typeof score === "number" ? (
                        <span className="text-[color:var(--yu)]">{score.toFixed(2)}</span>
                      ) : (
                        <span className="opacity-45">—</span>
                      )}
                    </td>
                    <td className="px-5 py-3 opacity-75">{dur(r)}</td>
                    <td className="px-5 py-3 opacity-65">{ts(r.started_at)}</td>
                    <td className="px-5 py-3 text-right whitespace-nowrap">
                      <Link
                        href={`/runs/${r.id}/dag`}
                        className="inline-flex items-center gap-1.5 text-[color:var(--yu)] hover:text-[color:var(--jin)] transition-colors"
                      >
                        <RuneIcon name="recon" size={12} tone="yu" />
                        天衍图
                      </Link>
                      <span className="mx-2 opacity-30">·</span>
                      <Link
                        href={`/runs/${r.id}/blackboard`}
                        className="inline-flex items-center gap-1.5 opacity-80 hover:text-[color:var(--jin)] transition-colors"
                      >
                        <RuneIcon name="blackboard" size={12} tone="yin" />
                        丹炉
                      </Link>
                    </td>
                  </motion.tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <RunCreateDialog open={open} onClose={() => setOpen(false)} />
    </div>
  );
}
