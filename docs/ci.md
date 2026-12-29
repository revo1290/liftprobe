# Running LiftProbe in CI

Collect paired observations with your existing test runner. The model, dataset, permitted tools, runtime budget and rubric should be pinned. Change one factor. Include failed attempts. Use a trusted test job and sanitized IDs.

```sh
python3 -I skills/liftprobe/scripts/liftprobe.py runs/paired.json --gate --json > result.json
```

| Exit | Meaning | Suggested response |
| --- | --- | --- |
| 0 | Comparable, no observed case or check regression | Check the absolute quality bar independently |
| 1 | A case or individual check passed less often | Inspect the affected case before adopting the edit |
| 2 | Invalid invocation or input | Fix collection or file format |
| 3 | No eligible A/B result | Supply matched, complete, independent trials |

The gate has zero tolerance. A single noisy loss trips it even when net success rises. Treat that as a review trigger. A gate can return zero when both arms fail every test. Pair it with your existing acceptance tests.

Try the included fixtures. The first exits 1, the second exits 3.

```sh
python3 -I skills/liftprobe/scripts/liftprobe.py examples/api.json --gate
python3 -I skills/liftprobe/scripts/liftprobe.py examples/session.json --gate
```

For structured output inspect `next_step`, `blockers`, `comparison.regressed` and `comparison.check_regressions`. For a non-comparable experiment, `comparison` is null. For a session, use `transitions` and `added` and do not try to estimate lift.

Only identifiers and derived statuses are needed in a CI report. Do not store sensitive observations in identifiers. Keep the original local data out of issues, build logs and public artifacts.
