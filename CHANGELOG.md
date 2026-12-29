# Changelog

## 0.3.0

Existing input files still work. The JSON output and the `--gate` exit codes changed.

Skill
- Rewrote the instructions as five steps. The cause is found with five ordered questions, and the suggested change must pass three tests that reject generic advice.
- Claims such as "done" no longer count as evidence. The answer has a fixed format that fits on one screen.

Scorer
- A/B results now have a verdict and a p-value. A loss that could be chance exits 4 and suggests a number of trials. Only a loss that chance is unlikely to explain exits 1.
- One missing observation no longer hides the whole comparison. The difference is shown as a range, and losses that hold either way are still reported.
- Known failures come before missing data in the next step, and the most frequent failure comes first.
- `0.1 + 0.2` now equals `0.3`. Added `tolerance`, and `min` with `max` in one check. Text compared with a number gives a warning.
- `--init` prints a file to fill in. `setup` and `checks` can be shared, `201` is short for `{"equals": 201}`, and missing observations can be left out.
- Input errors name the case, trial and check, suggest the right spelling, and are all listed at once.
- Added Japanese output (`--lang ja`, or automatic from the locale). Files saved by Windows PowerShell can be read.

Output changes for scripts: `version` is 2, `comparison.check_regressions` is replaced by `comparison.losses`, `cases[].*.check_passes` by `cases[].*.checks`, and `totals.*.missing_checks` by `totals.*.checks.unknown`. In a session, a failure whose fix was not verified moved from `lost_evidence` to `unconfirmed_fix`.

## 0.2.0

- Review the first and final delivery of a single task. Keep later scope separate. Distinguish real corrections from newly available evidence.
- Add optional conditional checks. An observation at the wrong workload cannot qualify as a pass.
- Add an evidence-based next step to text and JSON. Include the affected case or check where possible.
- Add an opt-in regression gate with separate outcomes for regression, invalid input and missing comparison evidence.
- Block comparisons for common moving model aliases. Experiment files from 0.1 remain valid.

## 0.1.0

- Introduce the portable Agent Skill, offline scorer, independent same-model experiments and multilingual usage examples.
