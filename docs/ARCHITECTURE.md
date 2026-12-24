# Architecture

## The big picture

```mermaid
flowchart TB
  UI[Next.js dashboard] -->|start, read events, approve| API[FastAPI]
  API --> DB[(PostgreSQL or SQLite)]
  W[Worker] -->|takes a run with a lease| DB
  W --> G[LangGraph workflow]
  G -->|checkpoint after each step| DB
  G --> B[Brain]
  B --> R[LLM router] --> P[Groq, Gemini, OpenRouter]
  B --> RU[Rules engine]
  G -->|MCP, read only| O[Observe server]
  G -->|MCP, needs approval| X[Operate server]
  O & X --> E[Environment service]
  E --> S[Sandbox process or GitHub job]
  S --> SH[Demo shop]
```

On a free host the worker runs inside the API process. It takes work only from the database, so it could move to its own process without code changes.

## Where things live

| Folder | Job |
|---|---|
| `shop/shoplite` | The shop we break. Standard library only. Knows nothing about AI. |
| `backend/anvik/agent/workflow.py` | The LangGraph steps |
| `backend/anvik/agent/brain.py` | Gets one decision, validates it, saves it |
| `backend/anvik/llm` | Prompts, compaction, provider router |
| `backend/anvik/tools` | The two MCP servers and the tool summaries |
| `backend/anvik/store.py` | Queue, leases, timeline, approvals |
| `backend/anvik/worker.py` | Runs one job safely |
| `backend/anvik/sandbox.py` | Runs the shop away from secrets |
| `backend/anvik/evals` | Measures the agent and records demos |
| `backend/anvik/watch` | Read-only check of a real app |
| `web` | Dashboard. `lib/view.ts` turns events into the screen, `lib/crew.ts` shows which agent is working, and `lib/results.ts` adds up the eval reports. |

## The demo shop

`storefront` calls `orders`, `pricing` and `inventory`. They share a real SQLite database.

Two ideas make it useful for testing:

1. **Time is virtual.** Query time is calculated from the number of steps SQLite executes. A missing index is truly slower, and the result is the same on every computer.
2. **State is a list of events.** An environment stores events such as "one minute of traffic" or "this operation". Replaying the list gives the exact same shop. A crash can never leave it half changed.

## One run

| Step | What happens |
|---|---|
| triage | Reads overall health |
| supervise | Chooses the next specialist, or decides that evidence is enough |
| investigate | A specialist makes one read-only tool call per step |
| diagnose | Names one cause. Unknown evidence IDs are rejected. |
| critique | Code first compares the claim with the measurements. If they contradict it, the team goes back at once. Otherwise the critic accepts the claim, or sends the team back once. |
| plan_fix | Picks one allowed operation, or says that no safe fix exists |
| approval | The run stops and holds no worker while it waits |
| execute | Applies the operation through the write server |
| verify | Sends new traffic and checks health |
| undo | Reverts a fix that did not help. After two failed fixes a human takes over. |
| keep | Leaves a fix in place that repaired one check and broke none, then looks for a second fault |
| recheck | `smart` and `multi`. Code fetches the data that can refute the diagnosis. For a suspected code bug it reads the difference of every recent release. |

There are four strategies. They share tools and scoring, so the comparison is fair.

| Strategy | Path |
|---|---|
| `oneshot` | A fixed set of data and one decision |
| `smart` | Starts like `oneshot`, then a second look and the critic. Calls the team only when needed. |
| `single` | One investigator, no critic |
| `multi` | The whole team every time |

### When smart mode calls the team

Any one of these is enough, and the reason is saved in the timeline as `team_called`:

1. The first diagnosis is `unknown`, or its confidence is below 0.6.
2. The measurements contradict it (`doubted` in the timeline), or the critic rejects it after the second look.
3. No safe fix is found.
4. The first fix did not work.

A model can be confident and wrong, so its own confidence is not enough. That is why the second look exists: for a slow query, code reads the query plans, and for a suspected release it reads the code difference. This costs no model call. The critic then compares the claim with that data.

### Two faults at once

A fix that repairs at least one failing check and breaks none stays in place. The agent then looks for the next cause, and the next fix needs its own approval. This loop always ends, because every kept fix repairs at least one of four checks.

## Crash safety

A worker can die at any line. Four mechanisms work together:

1. **Lease.** A worker owns a run for 120 seconds and keeps renewing. If it dies, the lease ends and another worker takes the run.
2. **Fencing number.** Each takeover increases a number. Every write checks it, so a frozen worker that wakes up later cannot write.
3. **Checkpoint and journal.** LangGraph saves the state after each step. Model answers are saved separately, so a repeated step does not pay for the same answer again.
4. **One-time key.** A fix is saved as an event with the key `run:fix:attempt`. The database allows this key once. A repeated step finds the fix already there.

LangGraph alone does not give the fourth guarantee. If a process dies after an action and before the checkpoint, the step runs again.

## Context compaction

A prompt has a budget of 5,000 estimated tokens. Full tool answers stay in the database. Each prompt is built again from the alert, short facts with IDs, and the newest evidence in more detail. Older detail is shortened first, and no ID disappears. Every model call also saves the estimated size without compaction, so the saving can be measured.

## Runbook search (RAG)

Runbooks are split by heading. BM25 finds matching words. With a Gemini key and `USE_EMBEDDINGS=true`, embeddings find similar meaning, and reciprocal rank fusion joins both lists. Vectors are stored in the database. With so few chunks, comparing all of them in Python is fast, so pgvector would add setup without a benefit.

## Read-only mode for a real app

1. `sources.py` reads the health pages, the Render log and deploys, and public GitHub commits. Its client can only send GET requests to those hosts.
2. `redact.py` hides personal data and secrets in every log line before any other code sees it.
3. `server.py` offers this as an MCP server with seven read tools. One of them compares the files in a traceback with the files that each commit changed.
4. `check.py` collects the same six facts every time. If nothing fails, no model is called. Otherwise one model names a cause and may ask for up to four more facts.
5. Code checks the answer. A cause must cite existing evidence, and a commit can be blamed only after its diff was read. If no answer passes, no cause is shown.

It uses one model and not the team, because the team was not better in the practice cases. Without log access the result is "logs missing", never "healthy".

## Decisions and their reasons

| Decision | Alternative | Reason |
|---|---|---|
| PostgreSQL as queue | Redis, Celery | One service fewer, and job state changes in the same transaction as data |
| JSON answers with Pydantic | Native tool calling | Same behaviour on every provider, and prompts can be rebuilt each step |
| Polling | WebSockets | Works with a server that sleeps, and replays use the same data |
| MCP for tools | Plain functions | Read and write are separate servers, and other MCP clients can use the read tools |
| Rules engine | Only models | Tests and demos work without quota, and it is a baseline to compare against |

Use the read tools from another MCP client, from the `backend` folder:

```powershell
.venv\Scripts\python -m anvik.tools.serve --scenario idx-stock
```
