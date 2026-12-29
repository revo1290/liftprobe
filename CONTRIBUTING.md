# Contributing

Bug reports, ideas and pull requests are welcome, in English or Japanese. 日本語でも歓迎です。

By taking part you agree to the [code of conduct](CODE_OF_CONDUCT.md). Contributions are licensed under the [MIT license](LICENSE).

## Report a problem or suggest a change

Open an [issue](https://github.com/revo1290/liftprobe/issues/new/choose) with a small made-up case, the current output and the output you expected. For security problems, see [SECURITY.md](SECURITY.md).

Never include real transcripts, personal details, tokens or private files.

## Set up

You need Python 3.10 or newer and git. There is nothing to install: all scripts use the standard library only.

```sh
git clone https://github.com/revo1290/liftprobe
cd liftprobe
python3 -m unittest discover -s tests -v
```

CI runs the tests on Linux with Python 3.10, 3.12 and 3.13, and scores two of the examples.

| Path | Contents |
| --- | --- |
| `skills/liftprobe/` | What users install: `SKILL.md`, `references/` and `scripts/` |
| `tests/` | Automated tests and the conversation scenarios |
| `examples/` | Made-up input files used by the docs and tests |
| `docs/` | Guides outside the skill |

## Rules for changes

- The skill's review must work without Python.
- The scorer and the gate work offline. Only the trial runner calls a model, and tests use a fake agent.
- After changing the skill's instructions, try the [conversation scenarios](tests/scenarios.md) in fresh sessions. The automated tests do not cover them.
- Update the English and Japanese text together. This covers the READMEs, the quickstart and the script messages.
- If you change the scorer's output, update the sample output in both READMEs. A test compares them.
- Note changes that users can see under "Unreleased" in the [changelog](CHANGELOG.md). Say so if existing input files or output formats are affected.

## Pull requests

Keep each pull request to one change. Branch from `main`, add or update tests for code changes, and fill in the pull request template.
