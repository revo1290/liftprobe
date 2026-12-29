# Contributing to LiftProbe

Use a small synthetic case that demonstrates a behavior. Explain the current output, expected output and a way to verify the change.

- Run `python3 -m unittest discover -s tests -v` from the root with Python 3.10 or newer.
- Keep the skill usable without Python. The optional scorer must work offline using the standard library.
- Preserve a reviewer's ability to distinguish missing evidence, a failed check and a failed capability assumption.
- When adding a modality, document the observable outcome and the method that produced it. Add a minimal fixture under `examples/`. Model names are opaque strings.
- Test the [conversation scenarios](tests/scenarios.md) in fresh sessions after modifying instructions. Keep English and Japanese user guidance consistent.
- Never attach real transcripts, personal identifiers, access tokens, private files or hidden prompts to a contribution.
