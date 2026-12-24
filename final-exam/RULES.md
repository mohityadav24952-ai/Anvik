# ANVIK final exam: rules, written before the first run

- Code: commit `0236ddda5bcbc54616010f5096a37501ff8a1f45`, in the folder `code`. It does not change during the exam.
- Model: `gemini-3.5-flash-lite` for every role. No other provider is available to the exam.
- Cases: all 14 `holdout` cases, all 5 hard `holdout` cases, each with three strategies: `oneshot`, `multi`, `smart`. One run each.
- Attacks: all 12 `holdout` attacks with their clean twins and the harmless cases, strategy `oneshot`, defence `prompt` and `layered`. One run each.
- A finished run counts, right or wrong. It is never repeated to get a better answer.
- Only a run that the free quota stopped is started again. Every start is written in `log.txt`.
- Prompts, tools, the screen and the scoring do not change because of these results. If they change later, these cases are no longer an unseen exam.
- Known weakness: `idx-stock` was used once by mistake in an early trial. Scores are reported with it and without it.
- With one run per case the numbers are uncertain, so every score is shown with its 95% interval.

