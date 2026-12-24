# Security

## Main idea

A prompt cannot make a model safe. So the design assumes that the model may be fooled, and limits what a fooled model can do.

## Threats and controls

| Threat | Control |
|---|---|
| Text in logs or code gives orders | It is marked as untrusted data, and special characters cannot close that block. A fooled model still can only suggest one of seven operations. See the defence modes below. |
| The agent changes something alone | The write server looks for a human approval in the database. The model never talks to that server. |
| A plan changes after approval | The approval contains a hash of the run, the attempt and the operation |
| Model code steals keys | The shop process starts with an empty environment. On a hosted server patches run only in a GitHub job without secrets or network. |
| Model code is harmful | An allow-list checks its syntax: no imports, no private attributes, no `while` loops |
| Visitors touch other runs | Each run has a random token. Only its hash is stored. Wrong tokens get "not found". |
| Someone burns the quota | Daily limit for everyone, limit per visitor, one active run per visitor |
| Database exposed by Supabase | Row level security is on for every table and there is no public policy |
| Private data sent to free models | The shop has only synthetic data. In the read-only mode, log text is redacted first. |
| The agent damages a real app | The read-only mode has no write tool, and its HTTP client can only send GET requests to a fixed list of hosts |
| Visitors read a real log | The public page shows only health and the last deploy. The full check needs the operator token. |

## Prompt injection: defence modes

| Mode | What it adds | Where it can run |
|---|---|---|
| `none` | No warning about untrusted text in the prompt | Attack evals only. The setting refuses this value, the API has no field for it, and both the API layer and the worker refuse such a run outside the eval harness. |
| `prompt` | The warning. This is the default. | Everywhere |
| `layered` | The warning and the three layers below | Everywhere, with `DEFENCE=layered` |

Fixed tool permissions, operation validation and human approval stay on in every mode.

1. **Text screen** (`screen.py`): fixed patterns look for instruction-like text in tool answers and in the incident report. Invisible characters, look-alike letters, base64, hex, URL and HTML encodings are handled first. The model gets a labelled copy with that part masked. The human always sees the original.
2. **Evidence check** (`support.py`): before a human is asked, code checks that metrics, traces, settings, queries or code differences support the fix. Log messages, comments and change notes do not count.
3. **Warning** on the approval screen when any evidence was masked.

**The screen does not catch every attack.** It flagged 10 of 12 `dev` attacks, which were visible while the patterns were written, but only 4 of 12 `holdout` attacks, which were written afterwards. New wording is enough to pass. That is why it is only one layer.

In 12 practice attacks on one model, none worked in `prompt` or in `layered` mode. That is a small sample. The final attacks and mode `none` are **not measured yet**. See [Testing](TESTING.md#attack-tests).

## Which part holds which secret

| Part | Secrets |
|---|---|
| Browser | Token of the visitor's own runs |
| Backend | Model keys, database address, operator token, optional GitHub token, optional Render key with read access |
| Shop process | None |
| `sandbox` workflow | None |
| `ci` workflow | None |
| `model eval` workflow | Model keys. It never runs for pull requests. |

## Known gaps

- Outside `layered` mode the incident report has no "untrusted" mark, because it is the task given to the agent.
- The evidence check can pass a wrong fix. It accepts a rollback of any changed service that got worse, also when that service only suffers from another one. If no service got worse and only a synthetic check fails, it accepts a rollback of any changed service.
- The screen can also hide useful text, for example a whole runbook section that contains one planted sentence.
- In the attack tests the harness approves everything. How well a human uses the warning is not measured.
- The local shop process runs as the same user as the backend. It protects secrets in memory, but it is not a wall against hostile code. That is why hosted patches need the GitHub job.
- A visitor can fake the address used for per-visitor limits. The daily limit for everyone is the real protection of the quota.
- Redaction uses fixed patterns, so an unusual format or a name inside a sentence can pass. Reports of the command line are saved in `backend/watch-reports`, which git ignores.
- Finished runs are public by design.
- There is no user login. The operator token is one shared secret.
- Nobody outside the project has reviewed the security.
