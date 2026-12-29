# Use in CI

- [Check requirements and scope](#check-requirements-and-scope) with `gate.py`
- [Compare A and B results](#compare-a-and-b-results) with `liftprobe.py`

## Check requirements and scope

Commit `.liftprobe/contract.json` and the skill folder, then run the gate on pull requests. See [mechanisms](../skills/liftprobe/references/mechanisms.md) for the contract.

```yaml
on: pull_request
permissions:
  contents: read
jobs:
  gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0  # --base needs the base branch.
          persist-credentials: false
      - run: python3 -I .claude/skills/liftprobe/scripts/gate.py --base "origin/$GITHUB_BASE_REF"
```

Set up whatever your `run` commands need before the last step. The contract is read from the base commit. If the base has none yet, the gate only warns and uses the branch's contract, so merge the contract first. The script itself comes from the branch under test: review changes to the skill folder. See also the [security policy](../SECURITY.md#using-the-gate-in-ci).

## Compare A and B results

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
