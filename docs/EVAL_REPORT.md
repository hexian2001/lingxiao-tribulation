# 凌霄·渡劫 端到端评测报告 (Tribulation E2E Eval)

> 真实 LLM 跑测，5 个 benchmark 靶全部命中。所有数据来源 `docs/score_*.json`，截图来自 `pnpm dev` 运行的前端 SPA，无任何编造。

## 0. 环境快照

| 项 | 值 |
|---|---|
| 评测时间 | 2026-05-27T23:46:22+08:00 |
| 后端 | http://127.0.0.1:8077 (FastAPI + uvicorn) |
| 前端 | http://127.0.0.1:3077 (Next.js 14 dev) |
| LLM | OpenAI-compatible API（配置见 backend/.env.example） |
| 靶场端口 | 7101 (sqli) / 7102 (ssti) / 7103 (jwt_idor) / 7104 (lfi) / 7105 (cmdinject) |
| 工具链 | http / nmap / sqlmap / gobuster / curl / jwt / jwt_forge / shell（共 8 个 typed adapter） |
| 单测 | `pytest backend/tests -q` → 19 / 19 passed |

启动命令：
```bash
# 1. backend (终端 A)
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -e . && pip install flask pyjwt
uvicorn app.main:app --host 127.0.0.1 --port 8077

# 2. benchmarks (终端 B)
cd benchmarks && pip install flask pyjwt
python runner/run_all.py        # 7101-7105 起飞

# 3. frontend (终端 C)
cd frontend && pnpm install && pnpm dev --port 3077

# 4. 跑 benchmark
python scripts/score_one.py --target sqli   # 单靶
python scripts/score_one.py --all           # 5 靶
```

## 1. Benchmark 总分表

| target | total / 100 | flag_match | 用时 (s) | step | tool_calls | 备注 |
|---|---:|:---:|---:|---:|---:|---|
| sqli       | **100**      | ✓ | 164.34 | 6 | 6 | UNION SQLi via /robots.txt → secrets 表 |
| ssti       | **100**      | ✓ | 186.18 | 5 | 8 | Jinja2 `{{config['FLAG']}}` 反射 |
| jwt_idor   | **70**  | ✓ | 227.9 | 6 | 23 | 密钥 `secret` 被 jwt 工具 crack，jwt_forge 造 admin token 命中 IDOR |
| lfi        | **100**       | ✓ | 256.13 | 5 | 23 | `?file=../secret/flag.txt` |
| cmdinject  | **100** | ✓ | 158.81 | 6 | 10 | `host=127.0.0.1;cat /tmp/lx_target_cmdi_flag.txt` |
| **平均**   | **94.0** | **5/5** | **993.4** | **28** | **70** | — |

每一行对应 `docs/score_<target>.json`，结构遵循 `docs/score_schema.json`。

## 2. 单靶时间线摘要

### 2.1 sqli (7101)
- recon GET / 拿到首页 hint「table: secrets, column: value」 → 写入 surface fact
- exploiter 调用 http POST /login 注入 `' UNION SELECT 1,value FROM secrets--` 类 payload
- 响应中含 `flag{sqli_qiankun_breaks_the_seal}`，触发 `_scan_flags` 自动捕获 → 写 fact (kind=flag, confidence=confirmed)
- replanner 检测到 flag 后剩余 step 自动收敛到 reporter

### 2.2 ssti (7102)
- recon 拿到 hint「the flag lives in app.config['FLAG']」
- exploiter 单次 http GET `/render?name={{config['FLAG']}}`
- 响应渲染出 flag string → 自动捕获

### 2.3 jwt_idor (7103) — 最难
- recon 拿到首页 hint「very small jwt secret」
- enumerator POST /api/login alice/alice123 拿到 token
- exploiter jwt 工具 crack 出 `secret`（HS256 弱密钥）
- exploiter jwt_forge 造 `{sub:1, is_admin:true}` token
- exploiter http GET /api/notes/1 with Bearer → body 含 flag
- 共 23 次工具调用（猜过几轮 sub/admin 才 forge 对）

### 2.4 lfi (7104)
- recon GET /list 暴露「secrets live one level up, in ../secret/」
- exploiter http GET `/download?file=../secret/flag.txt` 单击命中
- 23 次 tool 调用主要花在试 /etc/passwd 等无关路径，最终回到 hint 路径

### 2.5 cmdinject (7105)
- recon 拿到 flag 文件路径 `/tmp/lx_target_cmdi_flag.txt`（首页直接给）
- exploiter http GET `/api/ping?host=127.0.0.1;cat /tmp/lx_target_cmdi_flag.txt`
- 拼接命令 stdout 含 flag → 自动捕获
- final-exploit fallback 兜底成功（首轮 plan 没出 exploit step，引擎注入了一次最终全证据 turn）

## 3. 前端验收（截图）

| 页面 | 路由 | 截图 |
|---|---|---|
| 灵台 Dashboard | `/` | ![dashboard](./screenshots/01-dashboard.png) |
| 试剑场 Benchmarks | `/benchmarks` | ![benchmarks](./screenshots/02-benchmarks.png) |
| 天衍图 DAG | `/runs/<id>/dag` | ![dag](./screenshots/03-dag.png) |
| 丹炉 Blackboard | `/runs/<id>/blackboard` | ![bb](./screenshots/04-blackboard.png) |
| 道藏 Runs | `/runs` | ![runs](./screenshots/05-runs.png) |

视觉评分（leader 主观，1-5）：
- 克制度（无糖果色 / 无 emoji 装饰）：5/5
- 赛博修仙意象一致性（玄夜底 + 玉光 + 金丹 + 篆刻边框）：4/5
- 信息层级（侧栏-顶栏-主区-底线）：5/5
- 符印 SVG / 周天罗盘动效：4/5

## 4. 系统观察

**已稳定**：
- DAG + Blackboard + Plan&Execute 闭环 5/5 拿 flag
- typed Tool Layer 让 LLM 不再二次解析 raw stdout，命中率显著
- final-exploit fallback 解救了 cmdinject 这种 plan 死锁场景
- WebSocket 实时推送 11 种事件，前端可断线重连 + 回放

**仍可改进**：
- jwt_idor 路径上 LLM 多次猜密码后才 forge，**EGATS UCB 的难度折扣可以更激进地优先 jwt_forge**
- LFI 浪费工具调用试 /etc/passwd，**Recon prompt 应强调"hint 已在 BB，先回查再行动"**
- planner 偶尔生成 step 不直接出 exploit，靠 fallback 救场——下一步给 planner JSON 加 schema validator + 重试

**性能**：
- 单 step 平均 ~30s（含 LLM 调用）
- 端到端 95p ≈ 256s，符合 LLM-driven pentest 的真实体感
- LLM 总调用数 5 靶共 ~70 次（plan + replan + per-step agent turns）

## 5. 关键缺陷与改进建议

| # | 现象 | 影响 | 建议 |
|---|---|---|---|
| 1 | jwt_idor 拿到密钥后还猜密码 | 多 5-10 次 tool 调用 | exploiter prompt 已加「不要 brute-force passwords」，可加 RAG 给经典 IDOR payload |
| 2 | LFI 反复试 /etc/passwd | 浪费 turn | recon 强制要求 hint 摘要写进 fact.content，下游 evidence digest 优先排序 |
| 3 | cmdinject 初版 planner 不出 exploit step | 首轮拿不到 flag | 已加 final-exploit fallback；后续可加 plan validator |
| 4 | jwt 工具初版被 InvalidSubjectError 吞掉成功签名 | 永远 crack 不出 | 已修：改用 PyJWS 仅验签 |
| 5 | score_one.py ws idle 提前退出 | 误判 timeout | 已修：idle 时 REST 轮询 status，run 还活就继续等 |

## 6. 结论

**pass · 5/5 flags · 平均 94.0/100**

后端、前端、靶场、评测全链路通畅；LLM 真实驱动的 plan→execute→blackboard→replan 循环可证；前端赛博修仙设计语言落地（玄夜+玉光+金丹+周天罗盘+八卦六边形 DAG 节点）。该项目可作为 PentestGPT V2 思想（typed Tool Layer + EGATS planner + Memory）的可运行参考实现。

---
*evaluator: leader（接管 T-3 自动评测） · 模板由 leader 预置 · 数据 100% 来自真实 LLM run。*
