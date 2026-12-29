# Use in CI

- [Check requirements and scope](#check-requirements-and-scope) with `gate.py`
- [Compare A and B results](#compare-a-and-b-results) with `liftprobe.py`

## Check requirements and scope

`gate.py` can check every pull request. This catches mistakes. It does not stop an author who sets out to get round it, because a pull request can edit the workflow itself. Have a person review changes to `.github/workflows` and to the skill folder.

A contract used in CI judges every pull request, so it differs from a [contract for one task](../skills/liftprobe/references/mechanisms.md):

- Keep only requirements that always hold, and leave out `allow`.
- In `protect`, list only paths that ordinary pull requests never change.
- A pull request that edits the contract always fails. A person has to review and merge it.

Merge the skill folder and `.liftprobe/contract.json` into the base branch first. Then add the workflow:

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
      # Set up what your run commands need here.
      - run: |
          git worktree add --detach "$RUNNER_TEMP/base" "origin/$GITHUB_BASE_REF"
          python3 -I "$RUNNER_TEMP/base/.claude/skills/liftprobe/scripts/gate.py" --base "origin/$GITHUB_BASE_REF"
```

The script and the contract both come from the base branch, while the commands run against the pull request's code. If you installed the skill in `.agents/skills`, change the path.

Files that setup steps create or rewrite under a `protect` path count as changes. Keep them ignored by git, or list them in the contract's `ignore`.

| Exit | Meaning |
| --- | --- |
| 0 | Every `run` requirement passed and nothing unwanted changed. `manual` requirements are still unchecked. |
| 1 | A requirement failed, or a file or the contract changed that should not have |
| 2 | Invalid contract, no contract in the base, or unknown revision |

If the base has no contract, the gate exits 2 without running any command, even when the branch has one. So the pull request that first adds the contract fails this check: merge it before adding the workflow. See also the [security policy](../SECURITY.md#using-the-gate-in-ci).

## Compare A and B results

Record paired A and B results with your own test runner, in the [scorer format](../skills/liftprobe/references/measurement.md). Then run the scorer. The paths below are for `.claude/skills`; change them if the skill is elsewhere.

```sh
python3 -I .claude/skills/liftprobe/scripts/liftprobe.py runs/paired.json --gate --json > result.json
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
python3 -I .claude/skills/liftprobe/scripts/liftprobe.py runs/paired.json --gate || status=$?
if [ "$status" -eq 4 ]; then echo "::warning::Possible regression. Rerun with more trials."; else exit "$status"; fi
```

In the JSON, start with `comparison.verdict`, `comparison.losses` and `next_step`. `comparison` is null when the runs cannot be compared, and `blockers` says why.

The output includes case and check names. Keep private details out of them.
