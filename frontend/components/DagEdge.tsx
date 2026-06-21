"use client";
import { BaseEdge, getBezierPath, type EdgeProps } from "reactflow";

/**
 * 自定义边：
 *  - 主 path: 极淡的金/月银，作为底层经络
 *  - 上层 path: 玉光绿 + dasharray 流动 → "剑气拖尾"
 */
export default function DagEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
  markerEnd,
}: EdgeProps<{ active?: boolean }>) {
  const [path] = getBezierPath({
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    curvature: 0.32,
  });

  const active = data?.active === true;

  return (
    <>
      <BaseEdge
        id={`${id}-base`}
        path={path}
        style={{
          stroke: "rgba(203,213,245,0.18)",
          strokeWidth: 1.2,
        }}
        markerEnd={markerEnd}
      />
      <path
        d={path}
        className={active ? "sword-flow" : ""}
        fill="none"
        stroke={active ? "var(--yu)" : "var(--jin)"}
        strokeOpacity={active ? 0.95 : 0.35}
        strokeWidth={active ? 1.4 : 1}
        style={{
          filter: active ? "drop-shadow(0 0 4px var(--yu))" : undefined,
        }}
      />
    </>
  );
}
