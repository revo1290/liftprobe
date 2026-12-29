# Turning a failure into a mechanism

An instruction asks the model to behave. A check finds out whether it did. Prefer checks a machine can run, and add them when the same problem has happened more than once or would be costly once.

## The contract

`gate.py` reads one file that says what the task must achieve and what it may touch.

```sh
python3 -I scripts/gate.py --init > .liftprobe/contract.json
```

```json
{
  "version": 1,
  "requirements": [
    {"id": "comma-yen", "text": "'1,200円' gives 1200", "run": "python3 -m pytest tests/test_price.py -q -k comma"},
    {"id": "tone", "text": "The error message reads politely", "manual": true}
  ],
  "allow": ["src/price.py"],
  "protect": ["tests/**"]
}
```

| Field | Meaning |
| --- | --- |
| `run` | A shell command. Exit 0 means met. |
| `manual` | Only a person can judge it. It is listed as not checked, never as passed. |
| `allow` | If present, any other changed file fails. |
| `protect` | Files that must not change. `.liftprobe/**` is always included. |
| `ignore`, `timeout` | Paths to disregard, and seconds per command (default 300) |

`**` crosses folders, `*` and `?` do not, and a trailing `/` means everything below. Write one requirement per condition the user stated, including what must stay.

## Use it around a task

```sh
python3 -I scripts/gate.py --start   # before the work: records the commit, open edits and the contract
python3 -I scripts/gate.py           # before saying done: exit 1 lists what was dropped or changed
python3 -I scripts/gate.py --end     # when the task is over
```

Write and read the contract before the work. A contract written afterwards tends to describe what was done. Run a new check once against the failure it is meant to catch and see it fail.

A contract describes one task. Once it is over, run `--end` and delete the contract, or keep only requirements that always hold and drop `allow`. Otherwise later work is judged by it. If the checks create files that git does not ignore, list them in `ignore`.

Its commands run with your permissions. Do not run a contract you have not read.

## Make it run by itself

**CI**, for any agent. The contract is read from the base commit, so editing it in the branch does not weaken it, and the gate fails if the base has none. The branch can still edit the workflow and the script, so run the script from the base and have a person review workflow changes. A contract used here judges every pull request: keep only requirements that always hold, and leave out `allow`.

```sh
base=$(mktemp -d)
git worktree add --detach "$base" origin/main
python3 -I "$base/.claude/skills/liftprobe/scripts/gate.py" --base origin/main
```

If the skill is in `.agents/skills`, change the path.

**Claude Code**, as a Stop hook in `.claude/settings.json`. While the gate fails, the agent is sent back with the list. It is let go when a further attempt changes nothing, so it cannot loop. Ask the user before adding it.

```json
{"hooks": {"Stop": [{"hooks": [{"type": "command",
  "command": "python3 -I \"$CLAUDE_PROJECT_DIR/.claude/skills/liftprobe/scripts/gate.py\" --hook"}]}]}}
```

For other products, use their documented hook if they have one, or CI.

## What it cannot do

- It is a guard against mistakes, not against an adversary. An agent with shell access can remove the record in `.git`. CI with `--base` is the stronger check.
- It does not see files that git ignores.
- It checks what the contract says. A missing requirement is not checked.

## Other mechanisms

- **Skill:** a procedure that keeps being skipped or redone. Say in the description when to use it, then check that it is used.
- **Agent definition:** a reviewer that gets the request and the result but not the author's explanation.
- **Instruction file:** facts the model cannot guess. Keep it short.

After adding any of these, measure it with [trials.md](trials.md). A plausible mechanism that changes nothing is noise the model has to read.
