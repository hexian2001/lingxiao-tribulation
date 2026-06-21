"use client";
import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { useRouter } from "next/navigation";
import { X } from "lucide-react";
import { api, ApiError } from "@/lib/api";

interface Props {
  open: boolean;
  onClose: () => void;
  defaultGoal?: string;
  defaultTarget?: string;
  /** 创建后跳转目标，默认到 /runs/{id}/dag */
  redirect?: (runId: string) => string;
}

export default function RunCreateDialog({
  open,
  onClose,
  defaultGoal = "",
  defaultTarget = "",
  redirect,
}: Props) {
  const router = useRouter();
  const [goal, setGoal] = useState(defaultGoal);
  const [target, setTarget] = useState(defaultTarget);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setGoal(defaultGoal);
      setTarget(defaultTarget);
      setErr(null);
    }
  }, [open, defaultGoal, defaultTarget]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const submit = async () => {
    if (!goal.trim() || !target.trim()) {
      setErr("Goal 与 Target 都不能为空");
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      const r = await api.createRun({ goal: goal.trim(), target: target.trim() });
      const next = redirect ? redirect(r.run_id) : `/runs/${r.run_id}/dag`;
      onClose();
      router.push(next);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "后端不可达");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          className="fixed inset-0 z-50 flex items-center justify-center px-4"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
        >
          <div
            className="absolute inset-0 bg-black/65 backdrop-blur-sm"
            onClick={onClose}
          />
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-label="开炉 · 新建 Run"
            className="relative w-full max-w-[520px] card p-7 hairline shadow-rune"
            initial={{ y: 14, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: 8, opacity: 0 }}
            transition={{ duration: 0.22, ease: [0.22, 0.61, 0.36, 1] }}
          >
            <button
              type="button"
              aria-label="关闭"
              onClick={onClose}
              className="absolute top-3 right-3 p-1 opacity-60 hover:opacity-100 hover:text-[color:var(--jin)] transition-colors"
            >
              <X size={16} />
            </button>

            <div className="title-rule mb-1 text-[color:var(--jin)]">
              <span className="font-display text-[18px] tracking-[0.28em]">开炉</span>
            </div>
            <p className="text-[12px] uppercase tracking-[0.22em] font-mono opacity-55">
              forge a new tribulation run
            </p>

            <div className="mt-6 flex flex-col gap-4">
              <label className="flex flex-col gap-2">
                <span className="text-[11px] uppercase tracking-[0.22em] font-mono opacity-65">
                  Goal · 战意
                </span>
                <textarea
                  value={goal}
                  onChange={(e) => setGoal(e.target.value)}
                  rows={3}
                  placeholder="Capture flag from sqli at http://127.0.0.1:7101/"
                  className="w-full bg-[color:var(--ink-2)] border border-[color:var(--line)] rounded-md px-3 py-2 text-[13px] font-mono text-[color:var(--yin)] focus:outline-none focus:border-[color:var(--jin)]/60 transition-colors resize-none"
                />
              </label>

              <label className="flex flex-col gap-2">
                <span className="text-[11px] uppercase tracking-[0.22em] font-mono opacity-65">
                  Target · 靶
                </span>
                <input
                  value={target}
                  onChange={(e) => setTarget(e.target.value)}
                  placeholder="http://127.0.0.1:7101/"
                  className="w-full bg-[color:var(--ink-2)] border border-[color:var(--line)] rounded-md px-3 py-2 text-[13px] font-mono text-[color:var(--yin)] focus:outline-none focus:border-[color:var(--jin)]/60 transition-colors"
                />
              </label>

              {err && (
                <div
                  role="alert"
                  className="text-[12px] font-mono text-[color:var(--zhu)] border border-[color:var(--zhu)]/40 rounded-md px-3 py-2 bg-[color:var(--zhu)]/8"
                >
                  {err}
                </div>
              )}

              <div className="mt-1 flex items-center justify-end gap-3">
                <button
                  type="button"
                  onClick={onClose}
                  className="px-4 py-2 text-[12px] uppercase tracking-[0.2em] font-mono opacity-70 hover:opacity-100 transition-opacity"
                >
                  按下
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={submit}
                  className="relative px-5 py-2 text-[12px] uppercase tracking-[0.22em] font-mono text-[color:var(--jin)] border border-[color:var(--jin)]/55 rounded-md hover:bg-[color:var(--jin)]/10 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {busy ? "炉火点起…" : "开炉"}
                </button>
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
