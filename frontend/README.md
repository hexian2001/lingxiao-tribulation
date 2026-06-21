# 凌霄 · Tribulation Frontend

赛博修仙风格的 Next.js 14 SPA，对接后端 `http://127.0.0.1:8077`。

```
frontend/
├── app/
│   ├── layout.tsx              # 全局壳：侧栏 + 顶部 status + 底部金线
│   ├── globals.css             # CSS 变量 / 字体 / 动效 keyframes / reduced-motion
│   ├── page.tsx                # 灵台 Dashboard（周天罗盘 + 总览 + 最近 5 个 runs + 开炉）
│   ├── runs/page.tsx           # 道藏（runs 表格）
│   ├── runs/[id]/dag/page.tsx  # 天衍图（ReactFlow + drawer）
│   ├── runs/[id]/blackboard/page.tsx  # 丹炉（facts/intents 时间线）
│   └── benchmarks/page.tsx     # 试剑场（5 靶卡 + 出剑）
├── components/
│   ├── Sidebar.tsx
│   ├── TopStatus.tsx
│   ├── RunCreateDialog.tsx
│   ├── FactCard.tsx
│   ├── DagNode.tsx
│   ├── DagEdge.tsx
│   └── RuneIcon.tsx
├── lib/
│   ├── api.ts        # fetch wrapper：/api/info /api/runs ...
│   ├── ws.ts         # /ws/runs/{id} hook，自动重连 + 事件回放
│   ├── store.ts      # Zustand：runs / plan / blackboard 缓存
│   └── types.ts      # 与 backend/app/core/schemas.py 对齐
└── public/runes/     # 专属符印 SVG（recon/enumerate/exploit/report 等）
```

## 启动

```bash
pnpm install
pnpm dev          # 起在 http://localhost:3077
```

构建与生产：

```bash
pnpm build
pnpm start
```

类型检查：

```bash
pnpm typecheck
```

## 后端代理

`next.config.mjs` 中通过 `LX_BACKEND_URL`（默认 `http://127.0.0.1:8077`）做：

- `/api/*` rewrite → backend `/api/*`
- `/health` rewrite → backend `/health`
- WebSocket 直接走 `ws://127.0.0.1:8077/ws/runs/{id}`（浏览器侧连）

如需切换后端，例如：

```bash
LX_BACKEND_URL=http://10.0.0.5:8077 pnpm dev
```

## 设计要点（克制 + 极致细节）

- **配色** 全部走 CSS variables：玄夜底 `--xuan` / 玉光绿 `--yu` / 金丹金 `--jin` / 朱砂赤 `--zhu` / 月银白 `--yin` / 微辉 `--glow`。禁糖果色 / 禁鲜艳渐变。
- **字体** Cinzel + Noto Serif SC（标题），Inter + Noto Sans SC（正文），JetBrains Mono（代码）；通过 `<link>` 加载，断网时退化系统字体。
- **视觉锚**
  - 灵台：周天罗盘 SVG hero，三层旋转 + 八卦标记 + 中央金丹脉冲。
  - 天衍图：八卦六边形 DAG 节点，按 status 染色（pending=月银 / running=玉光脉冲 / succeeded=金丹光晕 / failed=朱砂破裂），自定义 ReactFlow edge 含「剑气拖尾」流动 dasharray。
  - 丹炉：篆刻边框 evidence 卡（`.seal::before/::after` 角刻），flag 自带金丹光晕。
- **动效** Framer Motion ease-out 220ms；周天 90s 自转、罗盘逆 140s。`prefers-reduced-motion` 时全部退化为渐显，不再旋转、脉冲、流动。
- **背景** 暗色 + 极轻噪声纹理 + 偏移光晕（radial-gradient × 3）；不做花哨渐变。
- **图标** `public/runes/*.svg` 作为 mask 蒙版，用 token 颜色上色，"一套图标 N 种克制色调"。

## 响应式

- 桌面优先（lg / xl）。`md` 以下隐藏侧栏并堆叠列。
- 主要表格、卡片在 `md` / `lg` / `xl` 三档断点重排。

## 实时数据流

- 进入 run 页时先 `GET /api/runs/{id}` 灌一次 snapshot；
- 同时打开 `WS /ws/runs/{id}`，订阅 `run.status / plan.snapshot / step.status / fact.added / intent.added / tool.call / tool.result / agent.thought / log / run.finished`；
- WS 断开自动指数退避重连（0.5s..32s），后端在 connect 时会 replay buffer，无需前端补抓。
- 状态全部进 zustand store，DAG / Blackboard / drawer 各取所需。

## 验收

- `pnpm install && pnpm build` 通过
- `pnpm dev` 起在 3077
- 后端不存在时，灵台 / 道藏 / 试剑场仍正常渲染骨架并显示「后端未连接」hint
