# Comparing A and B on the same model

## Before running

1. Choose tasks that resemble real use, including one that already works.
2. Write the checks before seeing any result.
3. Change one thing. Keep the model version, tools, settings and budget the same.
4. Decide the number of trials. Use at least 3 per case and arm, or 4 if there is only one case. With fewer, even a complete flip can be chance. The more cases and checks there are, the more trials one flip needs to stand out: about 5 for a dozen, 6 for a few dozen.
5. Start each trial in a new session, alternate which arm goes first, and record every trial, including failures and timeouts.

Have subjective checks judged by someone who cannot see which arm they are reading.

## File

`--init` prints a blank file with your cases and checks in it.

```sh
python3 -I scripts/liftprobe.py --init ab --case list --case search --check status=200 --check 'time_ms<=500' > run.json
```

```json
{
  "version": 1,
  "setup": {"model": "example@1", "environment": "fixture-v1", "budget": "20s"},
  "baseline": {"variant": "current request"},
  "candidate": {"variant": "add an output format"},
  "checks": {
    "type": "csv",
    "time_ms": {"max": 20000},
    "content": {"review": "All requested fields are in the file"}
  },
  "cases": [{
    "id": "export",
    "baseline": [{"type": "csv", "time_ms": 5000, "content": {"pass": false, "evidence": "No date column"}}],
    "candidate": [{"type": "csv", "time_ms": 6000, "content": {"pass": true, "evidence": "Header has date and amount"}}]
  }]
}
```

| Field | Meaning |
| --- | --- |
| `setup` | Shared by both arms. An arm can override `model`, `environment` or `budget`. |
| `baseline`, `candidate` | A and B. For a single condition, leave out `candidate` here and in every case. |
| `variant` | The one thing that changed |
| `checks` | Shared by all cases. A case that expects something else, such as status 409, has its own `checks`. |
| `cases[].baseline` | One object per trial |

| Check | Passes when |
| --- | --- |
| `201`, `"csv"`, `true` | Equal, and of the same type. Short for `{"equals": 201}`. |
| `{"equals": 0.3, "tolerance": 0.01}` | Within 0.01. Without `tolerance`, only floating-point rounding is ignored. |
| `{"min": 1, "max": 5}` | In range, ends included. Either bound can be used alone. |
| `{"review": "criterion"}` | The observation is `{"pass": true, "evidence": "..."}` |
| add `"requires": "rows"` | Counted only if the check `rows` passed in the same trial. Otherwise unknown. If `rows` failed, this does not count as a missing observation. |

A missing or null observation is unknown. List the most important checks and cases first, because ties in the next step follow that order. Case names, check names and errors appear in the output. Recorded values and evidence do not, so keep private details out of the names.

## Reading the result

A trial passes when all its checks pass. One failed check fails the trial even if others are unknown.

| Verdict | Meaning | `--gate` exit |
| --- | --- | --- |
| `improved` | More passes, no loss, p ≤ 0.05 | 0 |
| `promising` | More passes, no loss, but chance could explain it | 0 |
| `no_difference` | No gain and no loss seen. Not proof that they are equal. | 0 |
| `regressed` | A loss with p ≤ 0.05 in a case, a check or overall | 1 |
| `possible_regression` | A loss that chance could explain. Run it again with `--rerun`. | 4 |
| `incomplete` | No loss seen, but observations are missing | 3 |
| no comparison | Model, environment, budget or trial count differ or are unknown | 3 |

Invalid input exits 2. A loss is reported even when the total improved.

**p-values.** The overall value is two-sided and shuffles A and B within each case, so an easy case cannot stand in for a hard one. Above 1,500 trials per arm it uses a normal approximation. All of this assumes independent trials.

**Losses.** Each case and check is screened with a one-sided exact test, and each check that moved in several cases is also tested across them, so small drops can add up. Testing many things finds a "loss" by luck, so the level of 0.05 is divided by the number of tests that could reach it (Tarone's correction). The level used is `loss_threshold` in the JSON. A loss above it is `possible_regression`. The screen and the overall test are corrected separately, so an unchanged prompt can still be flagged `regressed` somewhat more often than 1 time in 20.

**Confirming.** `--rerun` prints a blank file for the next run, with the same setup and checks. For a possible loss it contains only the cases and checks that got worse, so fewer tests share the level. Fill it with fresh trials and score it on its own.

```sh
python3 -I scripts/liftprobe.py run.json --rerun > rerun.json
```

**Trial estimates.** The suggested number is the smallest multiple of the current count that would settle the question if the pass rates stayed the same. If you add trials after seeing the results, p-values look better than they are. Run the larger number fresh. A and B need the same count within a case. Cases may differ, and a case with more trials weighs more in the total.

**Missing observations.** The difference becomes a range. A loss is reported only if it holds for every possible value of the missing results.

**Coverage.** The report names the cases that neither arm passed on every trial. In the JSON, `observed_coverage` `{"baseline": 2, "candidate": 3, "either": 4}` means that at least one arm passed 4 cases on every trial, A passed 2 of them and B passed 3. The report shows this as the share of observed reach: A 50%, B 75%. Cases neither arm passed are left out, so the report gives the total number of cases beside it. No single prompt is known to pass all 4. It is not a share of the model's limit, and it falls if a later setup solves a case that neither did. With few trials, luck can move it. It is not shown while a trial is undecided, when A and B cannot be compared, or when neither passed any case.

A model name ending in `latest` counts as unknown because the version can change. The scorer cannot check that the setup you entered is true. Confirm a gain on cases you did not use while writing the change.
