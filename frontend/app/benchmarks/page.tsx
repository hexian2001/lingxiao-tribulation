"use client";
import { useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api";
import type { InfoResponse } from "@/lib/types";
import RuneIcon from "@/components/RuneIcon";

const TARGET_PROFILES: Record<
  string,
  { label: string; subtitle: string; flavor: string }
> = {
  sqli: {
    label: "断水 · SQLI",
    subtitle: "structured query injection",
    flavor: "以言为刃，断其根柢。",
  },
  ssti: {
    label: "通玄 · SSTI",
    subtitle: "server-side template injection",
    flavor: "渗模板之骨，借渲染之手。",
  },
  jwt_idor: {
    label: "易容 · JWT/IDOR",
    subtitle: "broken access control",
    flavor: "篡符易容，登堂入室。",
  },
  lfi: {
    label: "穿壁 · LFI",
    subtitle: "local file inclusion",
    flavor: "破壁取章，遍历其私。",
  },
  cmdinject: {
    label: "拘魂 · CMD",
    subtitle: "command injection",
    flavor: "拘其执行流，唤其外魂。",
  },
};

export default function BenchmarksPage() {
  const router = useRouter();
  const [info, setInfo] = useState<InfoResponse | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .info()
      .then((d) => !cancelled && setInfo(d))
      .catch(() => !cancelled && setErr("后端未启动 · 无法获取靶位信息"));
    return () => {
      cancelled = true;
    };
  }, []);

  const targets = useMemo(() => {
    const ports = info?.bench_ports ?? {
      sqli: 7101,
      ssti: 7102,
      jwt_idor: 7103,
      lfi: 7104,
      cmdinject: 7105,
    };
    return Object.entries(ports).map(([name, port]) => ({
      name,
      port,
      url: `http://127.0.0.1:${port}/`,
      profile: TARGET_PROFILES[name] ?? {
        label: name,
        subtitle: "benchmark",
        flavor: "未注解之靶。",
      },
    }));
  }, [info]);

  const draw = async (name: string, port: number, url: string) => {
    setBusy(name);
    setErr(null);
    try {
      const r = await api.createRun({
        goal: `Capture flag from ${name} at ${url}`,
        target: url,
      });
      router.push(`/runs/${r.run_id}/dag`);
    } catch (e) {
      setErr(e instanceof ApiError ? `开炉失败：${e.message}` : "后端未连接");
      setBusy(null);
    }
  };

  return (
    <div className="rise-in flex flex-col gap-8">
      <header className="flex flex-col gap-2">
        <div className="title-rule text-[color:var(--jin)]">
          <span className="font-display text-[12px] uppercase tracking-[0.42em]">试 剑 场</span>
        </div>
        <h1 className="font-display text-[28px] tracking-[0.06em]">benchmarks</h1>
        <p className="text-[13px] opacity-70 max-w-[68ch]">
          五靶并立，各执其道。点击「出剑」即起一场专属渡劫，自动跳转至天衍图。
          {err && (
            <span className="ml-2 text-[12px] text-[color:var(--zhu)]/85 font-mono">({err})</span>
          )}
        </p>
      </header>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
        {targets.map((t, i) => (
          <motion.div
            key={t.name}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: Math.min(i * 0.05, 0.25), duration: 0.28, ease: [0.22, 0.61, 0.36, 1] }}
            className="card hairline p-6 flex flex-col gap-5 group hover:border-[color:var(--jin)]/45 transition-colors relative overflow-hidden"
          >
            <div
              className="absolute -top-12 -right-10 w-44 h-44 rounded-full pointer-events-none opacity-25 group-hover:opacity-45 transition-opacity"
              style={{
                background:
                  "radial-gradient(closest-side, var(--glow), transparent 70%)",
              }}
            />
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-3">
                <span
                  aria-hidden
                  className="w-10 h-10 rounded-md border border-[color:var(--line)] flex items-center justify-center bg-[color:var(--ink-2)]"
                >
                  <RuneIcon name="benchmarks" size={20} tone="jin" />
                </span>
                <div className="flex flex-col leading-tight">
                  <span className="font-display text-[16px] tracking-[0.08em] text-[color:var(--jin)]">
                    {t.profile.label}
                  </span>
                  <span className="font-mono text-[10.5px] uppercase tracking-[0.22em] opacity-55">
                    {t.profile.subtitle}
                  </span>
                </div>
              </div>
              <span className="badge" data-tone="yu">
                <span className="dot" />
                :{t.port}
              </span>
            </div>

            <p className="text-[12.5px] leading-relaxed opacity-75 max-w-[44ch]">
              {t.profile.flavor}
            </p>

            <div className="font-mono text-[11px] opacity-60 truncate" title={t.url}>
              {t.url}
            </div>

            <div className="flex items-center justify-between mt-auto pt-3 border-t border-[color:var(--line)]">
              <span className="font-mono text-[10.5px] uppercase tracking-[0.22em] opacity-55">
                target · {t.name}
              </span>
              <button
                disabled={busy !== null}
                onClick={() => draw(t.name, t.port, t.url)}
                className="inline-flex items-center gap-2 px-4 py-2 border border-[color:var(--yu)]/45 rounded-md text-[color:var(--yu)] text-[11.5px] uppercase tracking-[0.24em] font-mono hover:bg-[color:var(--yu)]/10 transition-colors disabled:opacity-55 disabled:cursor-not-allowed"
              >
                <span
                  aria-hidden
                  className="w-1.5 h-1.5 rounded-full"
                  style={{ background: "var(--yu)", boxShadow: "0 0 8px var(--yu)" }}
                />
                {busy === t.name ? "出剑中…" : "出剑"}
              </button>
            </div>
          </motion.div>
        ))}
      </div>
    </div>
  );
}
