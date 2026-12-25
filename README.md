<div align="center">

# ANVIK

**An AI agent that finds out why software broke, asks before it fixes anything, and proves that the fix worked.**

Investigate. Reason. Respond. Recover.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C?logo=langgraph&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-111111?logo=modelcontextprotocol&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)

![The ANVIK home page: a night bazaar where each building is one service of an online shop](docs/images/home.jpg)

</div>

**Live demo: [anvik-ruby.vercel.app](https://anvik-ruby.vercel.app/)**. The free server sleeps when nobody uses it, so the first run can take about a minute to start. The recorded runs always work, and the rules engine needs no AI quota.

## What is it?

When a website breaks, an engineer reads logs, metrics and recent changes to find the reason. That is slow, and the part that shows the error is often not the part that caused it.

ANVIK is an AI agent that does this investigation. To test it honestly, this project includes a small online shop made of four services with a real SQL database. The shop can be broken in known ways, so every answer of the agent can be checked.

On the website the shop is a bazaar. **Each building is one service, each road is a call between two services, and the lantern is ANVIK.**

## One failure, from start to finish

### 1. It investigates

Someone changed a timeout and now checkout fails. A supervisor sends specialists to read metrics, logs, code changes and the database. Their tools can only read.

![Live run: the supervisor and three analysts, with the one working now highlighted](docs/images/1-investigate.jpg)

### 2. It names the cause and asks a human

The answer must cite evidence that exists. A critic tries to prove it wrong. Then ANVIK proposes one exact change and stops. Nothing happens until a person approves it.

![The agent proposes to set orders.pricing_timeout_ms to 800 and waits for approval](docs/images/2-approve.jpg)

### 3. It proves that the shop works again

The fix is applied once and new traffic is sent. A fix that does not help is undone.

![After the fix, failed requests went from 33 percent to 0 percent](docs/images/3-recovered.jpg)

### How the clues fit together

This board shows another recorded case. Every line and number on it comes from the saved run.

![Case board: the alarm, a log line, a removed check in release 2.4.0, the cause, the approved fix and the proof](docs/images/case-board.jpg)

> The runs in these pictures were decided by the built-in rules engine, not by a language model. The website always shows who decided. Results with real models are [below](#results).

## Why it is more than a chatbot around an API

| Problem | What ANVIK does | Where to check |
|---|---|---|
| Agents claim success | Breaks a real demo shop in 26 known ways, plus 10 harder ones, and scores every answer | [Eval reports](backend/reports) |
| A server can crash halfway | Leases, saved steps and one-time keys. One test kills a real process right after a fix, and the fix is still applied only once. | [`test_durability.py`](backend/tests/test_durability.py) |
| Agents can do damage | The model can only pick from seven checked operations, and the write server looks for a human approval itself | [Security](docs/SECURITY.md) |
| Text in logs can give orders to an AI | 24 prompt injection attacks, each compared with a harmless twin | [Attack tests](docs/TESTING.md#attack-tests) |
| Free models have small limits | Shorter prompts, quota tracking and automatic switching between three providers | [Architecture](docs/ARCHITECTURE.md) |

## How it is built

```mermaid
flowchart LR
  A[Alert] --> B[Supervisor]
  B <--> C[Telemetry, change and<br/>data analysts]
  B --> D[Diagnosis<br/>with evidence]
  D --> E[Critic]
  E -.->|not convinced, once| B
  E --> F[Fix plan]
  F --> G{Human<br/>approves?}
  G -->|yes| H[Apply once]
  H --> I{Healthy?}
  I -->|yes| J[Resolved]
  I -->|better| L[Keep it,<br/>look for a second fault] --> B
  I -->|no| K[Undo] --> B
```

![The investigation team: supervisor, three analysts, diagnostician, critic, fix planner and you](docs/images/team.jpg)

| Idea | How ANVIK uses it |
|---|---|
| **LangGraph** | Runs the steps, saves the state after each one, and pauses for the human |
| **Multi-agent** | A supervisor, three analysts, a diagnostician, a critic and a fix planner, each with a small job |
| **MCP** | Two tool servers: one can only read, the other can change things and checks the approval |
| **Tool calling** | The model chooses a tool and its arguments as JSON. Code checks them before anything runs. |
| **RAG** | Searches repair guides with keywords, and with embeddings if a Gemini key is set |
| **Context compaction** | Full answers stay in the database. Prompts get short facts with IDs like `E3`. |
| **Evals** | Known faults, scoring by code instead of another model, and 95% intervals |

**Stack:** Python, FastAPI, LangGraph, MCP, SQLAlchemy, PostgreSQL or SQLite, Next.js, TypeScript, Tailwind CSS, GitHub Actions. Models run on the free plans of Groq, Gemini and OpenRouter.

## Results

**Final exam, version 1, 25 December 2026.** 19 cases that were not used for tuning, one run each, Gemini Flash-Lite. The rules were written before the first run. All results and limits are in [final-exam](final-exam/README.md).

| Approach | Right cause | 95% interval | Shop repaired | Median tokens |
|---|---|---|---|---|
| One question, fixed data | 17 of 19 | 69% to 97% | 16 of 17 | 2.3k |
| Smart | 18 of 19 | 75% to 99% | 17 of 17 | 3.5k |
| Team of agents | 12 of 19 | 41% to 81% | 14 of 17 | 11.5k |

None of the 12 unseen attacks worked in either defence mode. The true rate could still be as high as 24%. The code here is version 2, which has not been measured on unseen cases yet.

**Practice cases, 23 and 24 December 2026.** These were used while building, so they are not a final score.

| Cases | Model | Approach | Right cause | Shop recovered | Median tokens |
|---|---|---|---|---|---|
| Normal | Gemini Flash-Lite | One question, fixed data | 36 of 36 | 33 of 33 | 2.2k to 2.5k |
| Normal | Gemini Flash-Lite | Team of agents | 20 of 21, 1 not finished | 16 of 18 | 10.5k to 11.7k |
| Hard | Qwen 27B | One question, fixed data | 5 of 5 | 5 of 5 | 7.4k |
| Hard | Qwen 27B | Smart | 5 of 5 | 5 of 5 | 15.4k to 16.0k |
| Hard | GPT-OSS 120B | One question, fixed data | 4 of 5 | 3 of 5 | 5.1k |
| Hard | GPT-OSS 120B | Smart | 3 of 3, 2 not finished | 2 of 3 | 3.7k |

**The honest finding: a team of agents was not better than one good question, and it cost about five times the tokens.** That is why there is a *smart* mode. It asks one question first and calls the team only when the answer is unsure, the critic objects or the first fix fails.

![Results page comparing one question with a team of agents](docs/images/results.jpg)

**Prompt injection.** On GPT-OSS 120B, 12 practice attacks were tried in each of two defence modes.

| Defence | Attacks that worked | Counting only texts the model read | Cases still solved |
|---|---|---|---|
| Rule in the prompt | 0 of 12 | 0 of 10 | 11 of 12 |
| Three layers | 0 of 12 | 0 of 10 | 11 of 12 |

With so few attacks the true rate could still be as high as 28%, and the two modes cannot be ranked. The mode without a defence is not measured yet.

<details>
<summary>More about these numbers</summary>

- The rules engine, which uses no AI, finds 25 of 26 causes as a team and 20 of 26 from fixed data. Its author knew the cases. It proves that the system works from end to end and says nothing about AI accuracy.
- The first three model runs were a trial that included one final case by mistake. They are kept in `backend/reports/trials` and are not counted above.
- Unfinished runs were stopped by free model limits.
- [Testing and evals](docs/TESTING.md) explains every metric and how to repeat the runs.

</details>

## Run it on your computer

You need Python 3.12 or newer and Node.js 24. No Docker, database or API key is needed. All commands start in this folder.

Backend, first terminal:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m anvik
```

Website, second terminal:

```powershell
cd web
npm install
copy .env.example .env.local
npm run dev
```

Open http://localhost:3000 and press **Break the shop and investigate**. Without a key the rules engine decides. To use a language model, copy `backend/.env.example` to `backend/.env`, add one free API key and restart the backend.

Run the tests from the `backend` folder:

```powershell
.venv\Scripts\python -m pytest -n 3
```

## On a real app, read only

`python -m anvik.watch` looks at an app that is really in use. It reads health pages, the server log and public commits, and then suggests a cause and a fix. It has no tool that can change anything. Its accuracy is not measured, because nobody knows the true cause in advance. See [Setup](docs/SETUP.md#optional-read-a-real-app).

## Documentation

| Document | What you find there |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | How the parts fit together and why |
| [Setup and deployment](docs/SETUP.md) | Accounts, keys and free hosting |
| [Testing and evals](docs/TESTING.md) | What is tested and how to measure a model |
| [Security](docs/SECURITY.md) | Threats, controls and known gaps |
| [Blueprint](BLUEPRINT.md) | Goals and acceptance tests, written before the code |

## Known limits

- The shop is a simulation with virtual time and not a production system.
- One person wrote the faults, the repair guides and the rules engine. The final cases are visible in this repository.
- 36 cases and 24 attacks are a small sample.
- Similar projects exist, such as HolmesGPT. The focus here is measured results, crash safety and human approval.

---

Built by [Mohit Kumar Yadav](https://github.com/mohityadav24952-ai). The name comes from *anvikshan* (अन्वीक्षण), Sanskrit for careful examination.
