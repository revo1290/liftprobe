# Use in CI

Record paired A and B results with your own test runner, in the [scorer format](../skills/liftprobe/references/measurement.md). Then run:

```sh
python3 -I skills/liftprobe/scripts/liftprobe.py runs/paired.json --gate --json > result.json
```

| Exit | Meaning | What to do |
| --- | --- | --- |
| 0 | No loss seen | Continue. The cases may still fail in both arms, so keep your normal tests. |
| 1 | A case, a check or the total got worse, and chance is unlikely to explain it, even allowing for how many were tested | Do not adopt the change as it is |
| 2 | Invalid file or options | Fix the places named in the message |
| 3 | Not comparable, or observations are missing | Match the setups or fill the gaps |
| 4 | Something got worse, but it could be chance | Run the file that `--rerun` prints |

Any code other than 0 fails the job. To let possible losses through with a warning:

```sh
status=0
python3 -I skills/liftprobe/scripts/liftprobe.py runs/paired.json --gate || status=$?
if [ "$status" -eq 4 ]; then echo "::warning::Possible regression. Rerun with more trials."; else exit "$status"; fi
```

In the JSON, start with `comparison.verdict`, `comparison.losses` and `next_step`. `comparison` is null when the runs cannot be compared, and `blockers` says why.

The output includes case and check names. Keep private details out of them.
