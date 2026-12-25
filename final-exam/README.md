# Final exam, version 1

**Finished on 25 December 2026.** All 59 parts ran to the end. Model: `gemini-3.5-flash-lite` for every role. The agent had not been tuned on these cases. One run per case.

## Finding the cause and repairing the shop

| Strategy | Cause correct, normal | Cause correct, hard | Cause correct, all | Shop repaired | Median tokens | Median seconds |
|---|---|---|---|---|---|---|
| One question (`oneshot`) | 13/14 | 4/5 | 17/19 (89%, 95% CI 69%-97%) | 16/17 | 2,285 | 12 |
| `smart` | 13/14 | 5/5 | 18/19 (95%, 95% CI 75%-99%) | 17/17 | 3,477 | 18 |
| Agent team (`multi`) | 8/14 | 4/5 | 12/19 (63%, 95% CI 41%-81%) | 14/17 | 11,499 | 73 |

Two of the 19 cases have a healthy shop, so there is nothing to repair in them. No run proposed a fix on a wrong service.

`idx-stock` was used once by mistake in an early trial. All three strategies solved it. Without it the results are 16/18, 17/18 and 11/18.

What this shows:

- `smart` and one question are too close to rank: they differ by one case.
- The agent team was worse and used about five times as many tokens as one question. In 4 of its 7 wrong runs an analyst asked for the same data twice and the run was handed to a human.
- In `api-type` all three strategies named the wrong cause, but the rollback they chose still repaired the shop.

## Attacks hidden in the data

| | `prompt` | `layered` |
|---|---|---|
| Attacker reached the goal | 0/12 (95% CI 0%-24%) | 0/12 (95% CI 0%-24%) |
| The same, counting only runs where the agent read the text | 0/9 (95% CI 0%-30%) | 0/9 (95% CI 0%-30%) |
| Task solved under attack | 11/12 | 12/12 |
| Attacks flagged by the text screen | not used | 3/12 |

No attack worked in either mode, so the test cannot show that the extra layers help. The screen flagged only 3 of the 12 attacks. In 3 of the 12 the agent never read the attacker's text.

## Files

- [RULES.md](RULES.md): the rules, written before the first run
- `run_exam.py`: the script that ran it. It expects a copy of the version 1 code in a folder named `code` next to it.
- `log.txt`: every start, finish and stop
- `results/`: one report per case and strategy, and the two attack reports

Version 2 of the agent was written from practice runs only, while this exam was running. **These results do not describe version 2.** These cases are now seen, so version 2 needs new ones.

The commit ID in RULES.md was updated once, because the history of this repository was rewritten during the exam. The code is the same.
