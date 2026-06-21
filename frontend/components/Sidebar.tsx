"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { clsx } from "clsx";
import RuneIcon, { type RuneName } from "./RuneIcon";

interface NavItem {
  href: string;
  rune: RuneName;
  label: string;
  hint: string;
}

const NAV: NavItem[] = [
  { href: "/",           rune: "dashboard",  label: "灵台", hint: "Dashboard" },
  { href: "/runs",       rune: "runs",       label: "道藏", hint: "Runs" },
  { href: "/benchmarks", rune: "benchmarks", label: "试剑场", hint: "Benchmarks" },
];

export default function Sidebar() {
  const path = usePathname();
  return (
    <aside className="hidden md:flex flex-col w-[224px] shrink-0 border-r border-[color:var(--line)] bg-[color:var(--ink)]/30 backdrop-blur-sm">
      <div className="px-5 pt-7 pb-4">
        <Link href="/" className="flex items-center gap-3 group">
          <RuneIcon name="compass" size={28} tone="jin" className="opacity-90 group-hover:opacity-100 transition-opacity" />
          <div className="flex flex-col leading-tight">
            <span className="font-display text-[18px] tracking-[0.22em] text-[color:var(--jin)]">
              凌霄
            </span>
            <span className="font-mono text-[10px] uppercase tracking-[0.32em] opacity-60">
              Tribulation
            </span>
          </div>
        </Link>
      </div>

      <div className="px-5">
        <div className="gold-line opacity-60" />
      </div>

      <nav className="flex-1 px-3 py-4 flex flex-col gap-1">
        {NAV.map((item) => {
          const active =
            item.href === "/"
              ? path === "/"
              : path?.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={clsx(
                "group flex items-center gap-3 px-3 py-2.5 rounded-md transition-colors relative",
                active
                  ? "bg-[color:var(--ink-2)] text-[color:var(--jin)]"
                  : "text-[color:var(--yin)]/75 hover:text-[color:var(--yin)] hover:bg-white/3"
              )}
            >
              <span
                aria-hidden
                className={clsx(
                  "absolute left-0 top-2 bottom-2 w-[2px] rounded-full transition-opacity",
                  active ? "opacity-100" : "opacity-0",
                )}
                style={{ background: "var(--jin)", boxShadow: "0 0 8px var(--jin)" }}
              />
              <RuneIcon name={item.rune} size={20} tone={active ? "jin" : "yin"} />
              <span className="flex flex-col leading-tight">
                <span className="font-display text-[13px] tracking-[0.18em]">
                  {item.label}
                </span>
                <span className="font-mono text-[10px] uppercase tracking-[0.24em] opacity-55">
                  {item.hint}
                </span>
              </span>
            </Link>
          );
        })}
      </nav>

      <div className="px-5 pb-6">
        <div className="gold-line opacity-50" />
        <div className="mt-3 text-[10px] uppercase tracking-[0.28em] font-mono opacity-50 leading-relaxed">
          炁
          <br />
          周天 · 八十一度
        </div>
      </div>
    </aside>
  );
}
