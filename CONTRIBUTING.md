# Contributing

Open an issue or pull request with a small made-up case, the current output and the output you expected.

- Run `python3 -m unittest discover -s tests -v` with Python 3.10 or newer.
- The skill must work without Python. The scorer must work offline with the standard library only.
- After changing the skill's instructions, try the [conversation scenarios](tests/scenarios.md) in fresh sessions. The automated tests do not cover them.
- Update the English and Japanese text together.
- Never include real transcripts, personal details, tokens or private files.
