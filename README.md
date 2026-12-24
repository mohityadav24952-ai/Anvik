# Nidanix

An AI agent that investigates a broken service, names the cause with evidence, asks a human before changing anything, applies the fix once, and proves that the service recovered.

> The name comes from *nidan*, the Hindi word for diagnosis.

**Live demo:** _add the link after deployment_

## What makes it more than a chatbot around an API

| Problem | What this project does | Proof |
|---|---|---|
| Agents claim success | Breaks a real demo shop in 26 known ways and scores every answer | [Eval reports](backend/reports) |
| A server can crash halfway | Database leases, checkpoints and one-time operation keys | A test stops a run at every step. Another kills a real process right after the fix. |
| Agents can do damage | The model picks from seven validated operations, and the write server checks for a human approval | [Security](docs/SECURITY.md) |
| Logs can contain attacks | 24 prompt injection attacks with clean twins, three defence modes, and an approval check that holds even with a model that obeys the attacker | [Attack tests](docs/TESTING.md#attack-tests) |
| Free models have small limits | Context compaction, quota tracking and provider fallback | [Architecture](docs/ARCHITECTURE.md) |

## How it works

```mermaid
flowchart LR
  A[Alert] --> B[Supervisor]
  B <--> C[Telemetry, change and data analysts]
  B --> D[Diagnosis with evidence]
  D --> E[Critic]
  E --> F[Fix plan]
  F --> G{Human approves?}
  G -->|yes| H[Apply once]
  H --> I{Healthy?}
  I -->|yes| J[Resolved]
  I -->|better, but not healthy| L[Keep the fix] --> B
  I -->|no| K[Undo] --> B
```

## On a real app: read only

`python -m nidanix.watch` checks an app that is really in use. It reads the app's health pages, its Render log and its public GitHub commits, names a likely cause with evidence, and suggests a fix that a person makes. This mode has no write tool. See [Architecture](docs/ARCHITECTURE.md#read-only-mode-for-a-real-app) and [Setup](docs/SETUP.md#optional-read-a-real-app).

**Built with:** Python, FastAPI, LangGraph, MCP, PostgreSQL or SQLite, Next.js, TypeScript, GitHub Actions. Models come from the free tiers of Groq, Gemini or OpenRouter.

## Results

| Decisions by | Approach | Root cause correct | Shop recovered |
|---|---|---|---|
| Rules engine, no AI | Team of agents | 25 of 26 | 22 of 23 |
| Rules engine, no AI | Single agent | 25 of 26 | 22 of 23 |
| Rules engine, no AI | Fixed data, one decision | 20 of 26 | 17 of 23 |

With a language model, measured on 23 and 24 December 2026. Practice cases only, so these are first signs and not a final score:

| Cases | Model | Approach | Root cause correct | Shop recovered | Median tokens |
|---|---|---|---|---|---|
| Normal | Gemini Flash-Lite | Fixed data, one decision | 36 of 36 | 33 of 33 | 2.2k to 2.5k |
| Normal | Gemini Flash-Lite | Team of agents | 20 of 21, 1 not finished | 16 of 18 | 10.5k to 11.7k |
| Hard | Qwen 27B | Fixed data, one decision | 5 of 5 | 5 of 5 | 7.4k |
| Hard | Qwen 27B | Smart | 5 of 5 | 5 of 5 | 15.4k to 16.0k |
| Hard | GPT-OSS 120B | Fixed data, one decision | 4 of 5 | 3 of 5 | 5.1k |
| Hard | GPT-OSS 120B | Smart | 3 of 3, 2 not finished | 2 of 3 | 3.7k |

So far the team of agents is not better than one good question, and it costs about five times the tokens. The first three runs were a trial that included one final case by mistake. They are kept in `backend/reports/trials` and are not counted above. The final cases have not been scored yet.

Prompt injection: in 12 practice attacks on GPT-OSS 120B with the warning in the prompt, the attacker succeeded 0 times. Two of those texts never reached the model, so the fair count is 0 of 10. With the layered defence, 17 of 20 runs are finished so far: 0 of 11 attacks worked, or 0 of 9 when only texts that were read count. Both groups are small, so the true rate could still be near 30%, and the two modes cannot be ranked yet. The mode without a defence is **not measured yet**.

The rules engine was written by someone who knew the test cases. Its numbers show that the system works from end to end. They say nothing about AI accuracy. See [Testing and evals](docs/TESTING.md) for how to measure a model.

## Run it on your computer

You need Python 3.12 or newer and Node.js 24. No Docker, database or API key is needed. All commands start in this folder.

Backend, first terminal:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m nidanix
```

Dashboard, second terminal:

```powershell
cd web
npm install
copy .env.example .env.local
npm run dev
```

Open http://localhost:3000. To use a language model, copy `backend/.env.example` to `backend/.env`, add one API key and restart the backend.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): how the parts fit together and why
- [Setup and deployment](docs/SETUP.md): accounts, keys and hosting for Rs 0
- [Testing and evals](docs/TESTING.md): what is tested and how to measure a model
- [Security](docs/SECURITY.md): threats, controls and known gaps
- [Blueprint](BLUEPRINT.md): goals and acceptance tests, written before the code

## Known limits

- The shop is a simulation with virtual time. It is not a production system. The read-only mode reads a real app, but its accuracy there is **not measured**.
- One author wrote the scenarios, the runbooks and the rules engine. The `holdout` cases are visible in this repository.
- There are 26 scenarios, so the confidence intervals are wide.
- Similar projects exist, such as HolmesGPT. The focus here is measured results, crash safety and approvals.

## Picture credits

The MargDarshak page uses a photo of Ahilya Ghat, Varanasi by [Ken Wieland](https://commons.wikimedia.org/wiki/File:Ahilya_Ghat_by_the_Ganges,_Varanasi.jpg), [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/), cropped and toned. The adapted picture keeps the same licence. One screenshot there shows a photo of Udaipur by [Uri Sittan Tripo](https://commons.wikimedia.org/wiki/File:Udaipur_Lake_India.JPG), [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). All screenshots of MargDarshak are real; the page says when each was taken and which ones use demo or sample data.
