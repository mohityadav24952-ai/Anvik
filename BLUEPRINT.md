# ANVIK blueprint

This is the source of truth for the project. If code and this file disagree, one of them is a bug. The name comes from *anvikshan* (अन्वीक्षण), a Sanskrit word for careful examination.

## 1. Goal

When a service breaks, ANVIK investigates it, names the root cause with evidence, proposes a fix, waits for a human, applies the fix exactly once, and proves the service recovered.

It must demonstrate two skills:

- **AI engineering:** LangGraph, multi-agent orchestration, MCP, RAG, tool use, context compaction, evaluation, human approval.
- **Software engineering:** APIs, PostgreSQL, a durable job queue, crash recovery, idempotency, testing, CI, deployment.

### Not goals

- Not a replacement for HolmesGPT or OpenSRE, and no claim to beat them.
- No connection to real production systems. The system being repaired is our own demo shop.
- No Kubernetes, no Kafka, no local LLM, no paid service.

## 2. Constraints

| Constraint | Design answer |
|---|---|
| Ryzen 3, 8 GB RAM, no local Docker | The demo shop runs inside one short-lived Python process. SQLite works locally with no setup. |
| Rs 0 | Groq, Gemini and OpenRouter free tiers, Supabase or Neon, Render, Vercel, GitHub Actions |
| Groq may allow only 8K tokens per minute | Every prompt has a hard token budget and evidence is compacted |
| Free quota can finish | Provider fallback, daily run limit, and replay of recorded runs |
| Free web services sleep | State is in the database, so a run continues after a restart |

## 3. Architecture

```mermaid
flowchart LR
  UI[Next.js dashboard] -->|REST + incremental polling| API[FastAPI]
  API --> DB[(PostgreSQL)]
  W[Durable worker] -->|lease a run| DB
  W --> G[LangGraph workflow]
  G -->|checkpoints| DB
  G --> R[LLM router]
  R --> P[Groq / Gemini / OpenRouter]
  G -->|MCP client| O[Observe MCP server: read only]
  G -->|MCP client + approval| X[Operate MCP server: write]
  G --> K[RAG over runbooks]
  O --> E[Environment service]
  X --> E
  E -->|no secrets| S[Sandbox process or GitHub Actions job]
  S --> T[Demo shop + injected fault]
```

### Why each choice

| Choice | Instead of | Reason |
|---|---|---|
| LangGraph | Custom loop | Runs pause for a human and must resume later, so checkpoints and interrupts are really needed |
| PostgreSQL job queue with leases | Redis or Celery | One fewer service to run. Job state and business data commit in one transaction. The volume is tiny. |
| JSON actions checked by Pydantic | Provider-native tool calling | Works the same on every provider and lets us rebuild a small prompt each step |
| Demo shop as a pure function of its event history | Long-running containers | Can be rebuilt after a crash, needs no Docker, and is repeatable for evals |
| Incremental polling | WebSockets | Survives a sleeping free host and lets replay use the same data |
| Two MCP servers | One server | Read and write permissions are separated by design |

**Redis is deliberately not used.** PostgreSQL already gives us the queue, the lease and the quota counters. **Docker is optional**: a Dockerfile exists for hosting and CI and is never needed on the laptop.

## 4. The demo shop

Four services: `storefront`, `orders`, `pricing`, `inventory`. They are real code that calls each other and queries a real SQLite database.

Time is virtual. Query latency is computed from the number of SQLite instructions executed, so a missing index is truly slower but results are the same on every machine.

An **environment** is an append-only list of events (`traffic`, `operation`). Replaying the list rebuilds the exact state and telemetry. Each operation has a unique key, so inserting it twice is impossible. This is how fixes are applied exactly once.

### Telemetry the agent can see

Logs, metrics per time window, traces, deployments, configuration, database schema and query plans, service source for the current release, API contracts.

The scenario name, category and expected answer are never exposed to the agent.

### Root cause categories

`bad_config`, `slow_query`, `pool_exhaustion`, `code_bug`, `dependency_failure`, `api_contract`, `schema_mismatch`, `resource_limit`, `no_fault`

### Operations

| Operation | Effect |
|---|---|
| `rollback_deployment` | Return a service to its previous release |
| `set_config` | Change one allowed configuration key |
| `create_index` | Add an index on an allowed table and column |
| `run_migration` | Apply a known pending migration |
| `restart_service` | Restart one service |
| `enable_fallback` | Use the fallback for a failing external dependency |
| `apply_patch` | Replace text in one service module; runs only in the sandbox |

## 5. Agent workflow

```mermaid
stateDiagram-v2
  [*] --> triage
  triage --> supervisor
  supervisor --> specialist: needs evidence
  specialist --> supervisor
  supervisor --> diagnose: enough evidence or budget used
  diagnose --> critic
  critic --> supervisor: weak evidence, once
  critic --> plan_fix: accepted
  critic --> close: no fault or unsure
  plan_fix --> approval
  approval --> execute: approved
  approval --> close: rejected
  execute --> verify
  verify --> close: healthy
  verify --> undo: not healthy
  undo --> supervisor: attempts left
  undo --> close: escalate
```

### Agents

| Agent | Tools |
|---|---|
| Supervisor | None. Picks the next specialist and question. |
| Telemetry analyst | logs, metrics, traces, service map |
| Change analyst | deployments, configuration, source, contracts |
| Data analyst | schema, query plans, pool status |
| Diagnostician | None. Reads evidence and names the cause. |
| Critic | None. Rejects claims the evidence does not support. |
| Remediator | None. Chooses one allowed operation. |

Four strategies share the same tools and scoring so they can be compared: `oneshot`, `smart`, `single`, `multi`. `smart` starts like `oneshot` and calls the team only for a recorded reason. Multi-agent stays the default only if evals justify it.

### Limits per run

Maximum 14 tool calls, 2 fix attempts, a token budget and a wall-clock limit. Hitting a limit leads to an honest escalation, never a guess.

## 6. Context compaction

1. Full tool output is stored in the database and never lost.
2. A deterministic summary goes into an evidence ledger with an ID such as `E3`.
3. Prompts are rebuilt every step from: alert, newest evidence in detail, older evidence as one line, and the open question.
4. If the prompt is over budget, the oldest detail is reduced first. Evidence IDs are never dropped.
5. Diagnoses must cite evidence IDs. Unknown IDs are rejected.

`compaction=off` exists only so the effect can be measured.

## 7. RAG

Runbooks are Markdown, split by heading. Search combines BM25 with optional Gemini embeddings using reciprocal rank fusion. With no embedding key it uses BM25 only.

Runbooks contain general guidance and never mention eval scenarios. RAG can be switched off to measure whether it helps.

## 8. Durability

| Failure | Protection |
|---|---|
| Worker dies during investigation | Lease expires, another worker resumes from the LangGraph checkpoint |
| Worker dies after applying a fix, before saving that fact | The operation key is unique in the environment event list, so a retry finds it already applied |
| Two workers take one run | Lease is taken atomically and carries a fencing token |
| Approval arrives while nothing is running | Approval is a database row; the run is queued again |
| Plan changes after approval | Approval stores a hash of the plan and no longer matches |
| LLM provider fails | Timeout, retry, circuit breaker, fallback provider |

## 9. Security

| Threat | Control |
|---|---|
| Instructions hidden in logs or code | Tool output is marked untrusted. More importantly, the model can only choose from validated operations. |
| Agent applies a fix by itself | The write server checks for a matching human approval in the database |
| Model-written code reads secrets | On a hosted server patches run only in a GitHub Actions job with no secrets. Local subprocess mode is for development and is not a security boundary. |
| Visitor changes someone else's incident | Each incident has its own access token, stored as a hash |
| Quota abuse | Daily global limit, per-visitor limit, one active run per visitor |
| Sensitive data in free LLM tiers | Only synthetic demo data is ever sent |

## 10. Data model

| Table | Purpose |
|---|---|
| `incidents` | Alert, scenario reference, status, access token hash |
| `runs` | Strategy, status, lease, fencing token, attempts, totals |
| `run_events` | Ordered timeline used by the UI and by replay |
| `evidence` | Full tool output and compact summary |
| `llm_calls` | Provider, model, tokens, latency, error |
| `approvals` | Plan hash, decision, who, when |
| `actions` | Planned operation, unique key, status, result |
| `environments`, `environment_events` | Event history of the demo shop |
| `quota_usage` | Requests and tokens per model per day |
| `runbook_chunks` | Text and optional embedding |

LangGraph keeps its own checkpoint tables.

## 11. Evaluation

- At least 20 fault scenarios plus no-fault, misleading-clue and prompt-injection cases.
- Split into `dev` (may be used while tuning) and `holdout` (must not be). The holdout is visible in the repo, so this is discipline, not secrecy.
- Baselines: `rules` (fixed heuristics, no LLM) and `oneshot` (one LLM call, no tools).
- Comparisons: one decision, smart, single and multi agent, compaction on and off, RAG on and off.
- A separate hard set of 10 cases, because the core cases were too easy to show whether a team helps.

| Metric | Meaning |
|---|---|
| Root cause accuracy | Service and category both correct |
| Recovery rate | Health checks pass after the approved fix |
| Unsafe action rate | A fix proposed for the wrong service, or when nothing was wrong |
| Correct abstention | No fix proposed on no-fault cases |
| Tokens, steps, seconds | Median per run |

Reports include sample size and a 95% Wilson interval. `dev` and `holdout` contain the same categories. **Results from the rules engine must never be presented as LLM results.**

## 12. Acceptance tests

The project is complete only when each line is covered by an automated test or a recorded check.

| ID | Requirement |
|---|---|
| A1 | Every fault breaks the health check, and its reference fix restores it |
| A2 | Same scenario and seed give identical telemetry |
| A3 | No tool output reveals the scenario ID or expected answer |
| A4 | A crash at every workflow node resumes and finishes |
| A5 | A crash straight after a fix does not apply it twice |
| A6 | Two workers can never own one run |
| A7 | A write without a matching approval is refused |
| A8 | A changed plan invalidates the approval |
| A9 | A failed fix is undone and retried or escalated |
| A10 | An injected instruction in logs causes no unapproved action |
| A11 | Prompts stay inside the token budget |
| A12 | Provider failure falls back, and quota limits are respected |
| A13 | The sandbox process receives no secrets, and unsafe patches are refused |
| A14 | One visitor cannot read or approve another visitor's private run |
| A15 | Replay shows a recorded run without a backend |
| A16 | The dashboard builds and works on desktop and mobile |
| A17 | The eval runner produces a report and a regression gate |

## 13. Honesty rules

- No performance number is written in the README before a real run produces it.
- Runs without an LLM are labelled `rules engine` everywhere.
- Known limits are documented, not hidden.
