"use client";
import { useEffect, useState } from "react";
import { clsx } from "clsx";
import { useBackendHealth } from "@/lib/ws";
import { api } from "@/lib/api";

function fmtTime(d: Date) {
  return d.toTimeString().slice(0, 8);
}

export default function TopStatus() {
  const { ok, model } = useBackendHealth(7000);
  const [info, setInfo] = useState<{ version: string; tools: number } | null>(null);
  const [now, setNow] = useState<string>("");

  useEffect(() => {
    let cancelled = false;
    api
      .info()
      .then((d) => {
        if (!cancelled)
          setInfo({ version: d.version, tools: d.tools?.length ?? 0 });
      })
      .catch(() => {
        // backend 离线时不阻塞顶栏
      });
    return () => {
      cancelled = true;
    };
  }, [ok]);

  useEffect(() => {
    setNow(fmtTime(new Date()));
    const t = setInterval(() => setNow(fmtTime(new Date())), 1000);
    return () => clearInterval(t);
  }, []);

  return (
    <header className="hairline-bottom px-6 md:px-10 lg:px-14 h-14 flex items-center justify-between gap-6 bg-[color:var(--xuan)]/60 backdrop-blur-md sticky top-0 z-40">
      <div className="flex items-center gap-5 min-w-0">
        <div className="hidden md:flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.24em] opacity-70">
          <span>渡劫</span>
          <span className="opacity-50">/</span>
          <span>Tribulation Layer</span>
        </div>
        <div className="hidden lg:flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.22em] opacity-55 truncate">
          <span>model</span>
          <span className="text-[color:var(--jin)] truncate">
            {model || "—"}
          </span>
        </div>
      </div>

      <div className="flex items-center gap-3">
        {info && (
          <div className="hidden sm:flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.18em] opacity-65">
            <span>v{info.version}</span>
            <span className="opacity-40">·</span>
            <span>{info.tools} tools</span>
          </div>
        )}
        <span className="hidden sm:inline-block w-px h-3 bg-[color:var(--line)]" />
        <span className="font-mono text-[11px] tracking-[0.18em] opacity-65">
          {now}
        </span>
        <span
          className={clsx(
            "badge",
          )}
          data-tone={ok === null ? "dim" : ok ? "yu" : "zhu"}
          title={ok ? "backend online" : "backend offline"}
        >
          <span className="dot" />
          {ok === null ? "probing" : ok ? "online" : "offline"}
        </span>
      </div>
    </header>
  );
}
