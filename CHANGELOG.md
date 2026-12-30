# Changelog

## 0.5.0

Install
- Claude Code can install the skill as a plugin from this repository.
- Each release has a `liftprobe.zip` to upload to Claude.ai as a custom skill.

Percentages
- Asking what percentage you got now returns a number with its base: the requirements met for one result, or the share of observed reach for A and B. Before, the skill declined. It is still never a share of the model's limit, and there is no number without a result or a comparable record.
- The A/B report prints the share of observed reach, and `observed_coverage` in the JSON adds `candidate`. Input files are unaffected.

Gate
- `gate.py --base` now exits 2 and runs nothing when the base commit has no contract. Before, it ran the contract in the branch and could pass. In CI, merge the contract into the base branch first.
- An empty `--base` value is an unknown revision. Before, it was ignored.

Project
- Added a code of conduct, a security policy, issue forms and a pull request template. Expanded the contributing guide.
- The READMEs list requirements and all guides. The CI guide now covers `gate.py`.
- The mechanisms reference states what `gate.py --base` does not protect in CI.

Skill
- The description now loads the skill for questions about a delivered result, such as whether it passes, what to write next time or how much feedback helped.
- The conclusion is one sentence alone in its paragraph. The example in the skill showed two.
- A count and a form are graded separately, a denied permission is never suggested again, and a met request gets no extra ideas.
- Only the three grades appear in tables, code a change summary does not mention is unknown, and a denied command no longer ends the answer early.

Scenarios
- "A dropped requirement and an unrequested change" now expects '¥1,200' to be unknown, because the record does not give the original code.

## 0.4.0

Existing input files still work. Some verdicts, the report layout and parts of the JSON output changed.

Mechanisms
- Added `gate.py`: a contract of requirements and allowed paths that fails a task which drops one or changes something else. Works as a stop hook or in CI.
- Added `trial.py`: runs an agent on held-out tasks with and without a skill, agent or hook change and scores the difference.
- The review now puts its change into a check, hook, skill or agent definition where it can, and lists changes nobody asked for.

Scorer
- Far fewer false alarms with many cases. Losses are corrected for the number of tests (Tarone), so `regressed` needs stronger evidence and weak losses are `possible_regression` (exit 4, not 1). A check that drops a little in several cases is now tested across them.
- Added `--rerun`, which prints the blank file for the next run.
- Cases may have different trial counts. Only A and B within a case must match, so adding trials to one case no longer blocks the comparison.
- The next step names what to fill in or make equal. A blank file no longer prints a table of zeroes.
- The report lists losses first, marks uncertain ones `worse?` and names the cases neither arm passed.
- `--check` rejects typos such as `a==1` and `a=<5` instead of comparing against that text.

Output changes for scripts: `next_step.kind` can be `fill`, `change_variant` or `equalize`, and `match_controls` has `fields`. `confirm_loss` and `restore` may list `cases`, and `restore` may have no `case`. `comparison` adds `loss_threshold` and `check_losses`, and `trials_per_case` is null when cases differ.

Skill
- The answer now starts with what to do about the current result, before the grades. Texts to paste are shorter.
- A false claim no longer hides a missing input: supply what was missing first.
- Only the three grades are allowed, and a test run before the last edit is not evidence.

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
