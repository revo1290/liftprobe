# Security

## Supported versions

Fixes go into the latest commit on `main`. Older versions are not patched. To update, delete the installed `liftprobe` skill folder and any old clone, then [install](README.md#install) again.

## Reporting a problem

Open a [GitHub issue](https://github.com/revo1290/liftprobe/issues/new/choose). Say what you ran, what happened and what you expected, using a small made-up case.

Issues are public. Leave out tokens, personal details, real transcripts and private files. If the details alone would put users at risk, open an issue that says only that, and the maintainer will arrange how to receive them.

## What the tools run

| Tool | What it does with your machine |
| --- | --- |
| `liftprobe.py` | Reads the JSON you give it and prints a result. It runs no commands and uses no network. |
| `gate.py` | Runs each `run` command in the contract in a shell, with your permissions. |
| `trial.py` | Runs the agent command in the suite, then the contract's commands, with your permissions, in a temporary copy. |

A review by the skill sends its input to the AI service you use.

Read a contract or suite before you run it, as you would a shell script. Read a suite's fixtures and overlays too: the agent loads any hooks, settings and instruction files in them, which can run commands.

With `gate.py --hook` set as a Stop hook, the contract in the current checkout runs without asking. Do not run an agent with that hook on a branch you do not trust.

A temporary copy is not a sandbox, so use a container for code you do not trust.

## Using the gate in CI

`gate.py --base` reads the contract from the base commit, but the commands run against the code of the branch under test. Run the script from the base too, as in [Use in CI](docs/ci.md#check-requirements-and-scope). Keep secrets and write permissions out of a job that runs on pull requests from people you do not trust.

If the base commit has no contract, the gate uses the one in the branch, prints a warning and runs its commands. Commit the contract to the base branch before relying on it.

## What counts as a vulnerability

Please report, for example:

- a way for files in the branch under test to change which contract `gate.py --base` reads, when the base commit already has one
- a change to a protected path that the gate does not report, outside the limits below
- `gate.py` or `trial.py` running a command, other than git, that does not come from the contract or suite

These are documented limits rather than vulnerabilities:

- A contract or suite runs the commands written in it.
- The gate does not see files that git ignores, and it disregards `__pycache__`, `*.pyc` and the paths in the contract's `ignore`.
- The local gate guards against mistakes. An agent with shell access can get round it, for example by removing the start record in `.git`.
- A pull request can edit the CI workflow, and the skill folder if the workflow runs the script from the branch. Have a person review those changes.
- Code from the branch that runs earlier in the same job, such as a setup step, can tamper with the repository or the script.
