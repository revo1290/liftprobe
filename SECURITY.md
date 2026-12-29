# Security

## Supported versions

Fixes go into the latest commit on `main`. Older versions are not patched; copy the skill folder again to update.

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

Read a contract or suite before you run it, as you would a shell script. A temporary copy is not a sandbox, so use a container for code you do not trust.

## Using the gate in CI

`gate.py --base` reads the contract from the base commit, but the commands run against the code of the branch under test. Keep secrets and write permissions out of a job that runs on pull requests from people you do not trust.

If the base commit has no contract, the gate uses the one in the branch, prints a warning and runs its commands. Commit the contract to the base branch before relying on it.

## What counts as a vulnerability

Please report, for example:

- a way for the branch under test to weaken a contract that the base commit already has
- a change to a protected path that the gate does not report
- a command run from anywhere other than the contract or suite you passed

These are documented limits rather than vulnerabilities: a contract or suite running the commands written in it, an agent with shell access removing the start record in `.git`, and the gate not seeing files that git ignores.
