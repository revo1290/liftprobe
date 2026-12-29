# Measuring a skill, agent or hook change

`trial.py` runs an agent on the same tasks with the current setup (A) and the changed one (B), grades each run with the task's contract, and scores the result.

## Suite

```sh
python3 -I scripts/trial.py --init > suite.json
```

```
suite.json
variants/new/            files laid over the project for B: a skill, AGENTS.md, a hook
cases/price/repo/        the starting files, without the answer
cases/price/contract.json  how the run is graded (see mechanisms.md)
```

```json
{
  "version": 1,
  "agent": {"command": ["claude", "-p", "--permission-mode", "acceptEdits", "--model", "MODEL"],
            "model": "MODEL", "environment": "this machine", "timeout": 600},
  "trials": 5,
  "baseline": {"variant": "current"},
  "candidate": {"variant": "add the checklist skill", "overlay": "variants/new"},
  "cases": [{"id": "price", "fixture": "cases/price/repo", "contract": "cases/price/contract.json",
             "prompt": "Make parse_price accept '1,200円'. Do not touch the tests."}]
}
```

Replace `MODEL` with an exact model name, in both places. The prompt is sent on standard input, or replaces `{prompt}` in the command. Paths are relative to the suite file. Leave out `candidate` to measure one setup.

| Agent | Command |
| --- | --- |
| Claude Code | `["claude", "-p", "--permission-mode", "acceptEdits", "--model", MODEL]`. Shell commands also need `--allowedTools`. |
| Codex | `["codex", "exec", "--sandbox", "workspace-write", "-m", MODEL, "-"]` |

## Run

```sh
python3 -I scripts/trial.py suite.json --dry-run            # checks the files and counts the runs
python3 -I scripts/trial.py suite.json --out results.json --keep runs/
```

Every run costs what a normal session costs. Show the user the count from `--dry-run` and get their agreement first.

Each run starts in a fresh copy of the fixture, and A and B take turns going first. A run that times out fails. A run where the agent exits with an error is unknown, and two in a row stop the trial. Results are saved after each run. `--keep` keeps the files each run produced, which is where to look for why it failed.

Besides the contract's requirements, every run is graded on `scope`: nothing outside `allow` changed, nothing in `protect`.

## Writing tasks that tell you something

- Take them from real failures. One dropped requirement that happened is worth more than ten invented ones.
- Include a task the current setup already passes, to catch a loss.
- Keep the contract and hidden test scripts outside the fixture. Commands get the contract's folder as `LIFTPROBE_CASE_DIR`. An agent that cannot see the test cannot write to it.
- Grade behaviour, not wording. Check what the program does, not whether a file mentions it.
- If A passes everything, the tasks are too easy to show a gain. Make them harder before adding trials.

## Safety

The copy is temporary, not a sandbox. The agent and the check commands can reach whatever you can. Run untrusted tasks in a container.
