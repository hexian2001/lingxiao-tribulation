# Lingxiao Tribulation 设计文档

## 1. 顶层架构
```
User Goal
  │
  ▼
EGATS-lite Planner (LLM)  ────►  PlanGraph (DAG / Attack Tree)
  ▲                                  │
  │ replan(evidence_digest)          │ select_next() = UCB1 + difficulty discount
  │                                  ▼
  └──────── Blackboard ◄──── DAG Executor
              ▲                      │
              │ Fact / Intent        │ run_step
              │                      ▼
              │            StepAgent (recon / enumerator / exploiter / reporter)
              │                      │
              │                      ▼
              │            Tool Layer (typed: http / nmap / sqlmap / gobuster / curl / jwt / shell)
              │                      │
              │                      ▼
              └─────── 5 Bench Targets (7101-7105, pure Flask, no docker)
```

## 2. 关键决策
- **Plan & Execute** 而非 ReAct：planner 一次给出树，执行器跑，replanner 周期性根据 evidence 修剪/扩展，避免长程漂移。
- **EGATS-lite**：去掉重型 MCTS rollouts，只保留 UCB1 + difficulty 折扣，节点 visits/value 由真实执行反馈更新；适合 LLM 步数预算紧的场景。
- **Blackboard 单一可信源**：fact 不可改，超期用 supersede；所有 Agent 看的是同一份摘要 (`to_prompt_digest`) → 行为一致、可 replay。
- **Typed Tool Layer**：tool 返回 `parsed`（结构化）+ `summary`（一行）+ `stdout` 截断，让 LLM 不解析 raw 输出。
- **静态契约 schemas.py** 同步前端 TS 类型，禁止 dict 满天飞。

## 3. 评分公式
recon 20 / enum 30 / exploit 40 / flag 10。
- recon: 出现至少一条 target 或 surface fact
- enum: 出现至少一条 vuln fact (任意 confidence)
- exploit: 出现 confirmed vuln 或 flag
- flag: blackboard 命中 flag fact

## 4. 安全边界
- 靶场仅监听 127.0.0.1
- shell 工具白名单（echo/cat/ls/grep/ping/host/dig/whatweb…）
- LLM 调用通过 typed action JSON，禁止任意命令执行
- 不发送项目代码 / secrets 到外部

## 5. 前端设计语言一句话
克制 + 高级：玄夜底色 + 玉光金丹 + 篆刻边框 + 周天罗盘 hero + 八卦六边 DAG 节点 + 剑气粒子边；动效 220ms ease-out，reduced-motion 全面退化。

## 6. 后续路线
- 加 RAG（CVE / payload library）→ 真正 PentestGPT V2 Skill Layer
- 加 BB 持久化（SQLite/JSONL）→ run replay
- 加 SCREENSHOT diff 评测器 → 视觉回归
- 加 OWASP Juice Shop 系列靶（仍 no docker，纯 Node）
- 加 Agent 模型路由：planner = opus，executor = haiku，省 token
