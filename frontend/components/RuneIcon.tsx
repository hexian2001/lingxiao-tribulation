"use client";
import { clsx } from "clsx";

export type RuneName =
  | "compass"
  | "dashboard"
  | "recon"
  | "enumerate"
  | "exploit"
  | "report"
  | "runs"
  | "benchmarks"
  | "blackboard";

interface Props {
  name: RuneName;
  size?: number;
  className?: string;
  tone?: "yu" | "jin" | "zhu" | "yin";
}

const toneVar: Record<NonNullable<Props["tone"]>, string> = {
  yu: "var(--yu)",
  jin: "var(--jin)",
  zhu: "var(--zhu)",
  yin: "var(--yin)",
};

/**
 * 把 public/runes/*.svg 当作蒙版（mask），使用 token 颜色上色。
 * 一套图标 N 种克制色调。
 */
export function RuneIcon({ name, size = 22, className, tone = "yin" }: Props) {
  const url = `/runes/${name}.svg`;
  return (
    <span
      aria-hidden
      className={clsx("inline-block align-middle", className)}
      style={{
        width: size,
        height: size,
        backgroundColor: toneVar[tone],
        WebkitMaskImage: `url(${url})`,
        maskImage: `url(${url})`,
        WebkitMaskRepeat: "no-repeat",
        maskRepeat: "no-repeat",
        WebkitMaskSize: "contain",
        maskSize: "contain",
        WebkitMaskPosition: "center",
        maskPosition: "center",
      }}
    />
  );
}

export default RuneIcon;

