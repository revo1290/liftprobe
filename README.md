# LiftProbe

[![Check LiftProbe](https://github.com/revo1290/liftprobe/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/revo1290/liftprobe/actions/workflows/test.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

An Agent Skill for making AI work hold up. It reviews a finished task and turns the failure into a check, hook or skill change. Two tools back it: a gate that fails a task which drops a requirement or changes things it was not asked to, and a trial runner that measures whether a skill or agent change really helped.

[日本語](README.ja.md) · [Try it without installing](docs/quickstart.md) · [Comparing A and B](skills/liftprobe/references/measurement.md) · [Use in CI](docs/ci.md)

## Requirements

| To use | You need |
| --- | --- |
| The skill's review | An AI tool that loads Agent Skills |
| `liftprobe.py` (scorer) | Python 3.10 or newer |
| `gate.py` (gate) | Python 3.10 or newer, and git |
| `trial.py` (trials) | Python 3.10 or newer, git, and an agent CLI such as Claude Code or Codex |

The scripts use the standard library only. CI tests them on Linux.

## Install

Run this in the project where you want to use it.

```sh
npx skills add revo1290/liftprobe --skill liftprobe
```

Without Node.js, copy the skill folder.

```sh
git clone --depth 1 https://github.com/revo1290/liftprobe /tmp/liftprobe
mkdir -p .claude/skills
cp -R /tmp/liftprobe/skills/liftprobe .claude/skills/
```

`.claude/skills` is for Claude Code. For Codex, Gemini CLI or GitHub Copilot use `.agents/skills`.

In Claude Code you can install it as a plugin instead. Type these in a session.

```
/plugin marketplace add revo1290/liftprobe
/plugin install liftprobe@liftprobe
```

The command is then `/liftprobe:liftprobe`. The commands below assume the skill is in `.claude/skills`, so to run the scripts yourself or from a hook or CI, use one of the two methods above.

For Claude.ai, download [liftprobe.zip](https://github.com/revo1290/liftprobe/releases/latest/download/liftprobe.zip) and upload it as a [custom skill](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills).

## Stop dropped requirements and unrequested changes

Write what the task must achieve and what it may touch, once, before the work.

```json
{
  "requirements": [
    {"id": "comma", "text": "'1,200円' gives 1200", "run": "python3 -m pytest tests/test_price.py -q -k comma"}
  ],
  "allow": ["src/price.py"],
  "protect": ["tests/**"]
}
```

```sh
python3 -I .claude/skills/liftprobe/scripts/gate.py --start   # before the work
python3 -I .claude/skills/liftprobe/scripts/gate.py           # before "done"
```

It exits 1 while a requirement is unmet or a file changed that should not have. It runs as a Claude Code Stop hook or in CI: [mechanisms](skills/liftprobe/references/mechanisms.md).

## Measure a skill or agent change

```sh
python3 -I .claude/skills/liftprobe/scripts/trial.py suite.json --out results.json
```

It runs your agent on held-out tasks with and without the change, grades each run with a contract the agent cannot see, and compares the two. See [trials](skills/liftprobe/references/trials.md) and the [example suite](examples/trial/suite.json). These runs call a model and cost money.

## Review a task

When a task is done, type `/liftprobe` in the same chat (`$liftprobe` in Codex), or ask something like "why did I have to correct this so often?"

Say you asked for a double-registration fix and a regression test. The assistant reported that the test passed, but the log shows the test run was denied. The review looks like this:

> **Conclusion.** Not ready to use: the test was added but never ran, so the claim that it passed has no support.
>
> **Do now:** "Run the new test and paste the command and the last line of its output. If you cannot, write 'not run'."
>
> | Requirement | Grade | Evidence |
> | --- | --- | --- |
> | Add a regression test | met | The diff has a test that sends the same ID twice |
> | Return 409 on resend | unknown | The test run was denied |
>
> **Where it broke:** the check before reporting.
>
> **Next time:** add "resend returns 409" to `.liftprobe/contract.json` as a test command, and run `gate.py` before reporting.
>
> **How to tell it worked:** the gate fails when the test cannot run or does not pass.

If the conversation contains a first and a corrected result, the review also separates what was fixed from what got worse.

## What percentage did you get?

The answer is a number that says what it is a percentage of.

| What you have | Number |
| --- | --- |
| One result | Requirements met out of those you asked for. Unknowns make it a range: 2 met, 2 unknown and 1 not met of 5 is 40 to 80%. |
| Comparable trials of A and B | Share of observed reach: of the cases A or B passed every trial, how many each passed every trial |

Neither is a share of the model's limit. The share of observed reach leaves out cases neither A nor B solved, and falls if a later setup solves one. With few trials, luck can move it. There is no number when a trial is undecided, A and B cannot be compared, or there is no result.

## Compare two prompts

Call the current prompt A and the edited one B, and run the same tasks several times with each. The scorer needs Python 3.10 or newer and no packages. It does not call a model or send data.

Create a file to fill in, with your cases and checks:

```sh
python3 -I .claude/skills/liftprobe/scripts/liftprobe.py --init ab \
  --case list --case search \
  --check status=200 --check 'time_ms<=500' > run.json
```

Replace each `null` with a result. Leave `null` where you did not check. If one case needs different conditions, give that case its own `checks`. Then score it:

```sh
python3 -I .claude/skills/liftprobe/scripts/liftprobe.py run.json
```

For the [made-up API example](examples/api.json) it prints:

```text
Verdict: hold B. Some results got worse, but it could be chance.
Next: [empty-id / status] Before adopting B, rerun only this case in fresh sessions (about 3 trials per case and arm if these rates hold).
  Blank file for that run: repeat this command with --rerun > rerun.json

A: 2/5 trials passed (40%)
B: 3/5 trials passed (60%)
B - A: +20 points (the total alone could easily be chance, p = 1)
Share of observed reach: A 50% -> B 75% (counts 4 of 5 case(s), those A or B passed every trial; not a share of the model's limit)

  Case               A    B    Change  Failed or unknown in B
  empty-id           1/1  0/1  worse?  status passes 1 -> 0
  duplicate          0/1  1/1  better
  missing-id         0/1  1/1  better
  concurrent-create  0/1  0/1  same    records failed 1/1
  1 more case(s) passed every trial.
Neither A nor B passed every trial of: concurrent-create
```

The pass rate rose from 40% to 60%, but `empty-id` went from pass to fail. With one trial each, that could be chance, so the scorer asks for more trials of that case before you adopt B. This makes the blank file for them:

```sh
python3 -I .claude/skills/liftprobe/scripts/liftprobe.py run.json --rerun > rerun.json
```

[Comparing A and B](skills/liftprobe/references/measurement.md) explains the verdicts and the calculation.

## What it does not do

- It cannot say what percentage of the model's limit you reached. Nothing measures that limit.
- It does not rank different models.
- It does not check that the results you enter are true.
- A review is only as good as the AI running it and the records available.

A review sends its input to the AI service you use. Remove confidential details first.

## Sources

- Evaluation guides: [Agent Skills](https://agentskills.io/skill-creation/evaluating-skills), [OpenAI](https://developers.openai.com/api/docs/guides/evaluation-best-practices), [Anthropic](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- Skill locations: [Claude Code](https://code.claude.com/docs/en/skills), [Codex](https://developers.openai.com/codex/skills/), [Gemini CLI](https://geminicli.com/docs/cli/skills/), [GitHub Copilot](https://docs.github.com/en/copilot/concepts/customizations/agent-skills)
- Related tools: [Promptfoo](https://www.promptfoo.dev/docs/) runs evaluations across providers. [Prompt Sensei](https://github.com/chengzhongwei/Prompt-sensei) coaches prompt writing.

## Documentation

| Guide | Contents |
| --- | --- |
| [Try it without installing](docs/quickstart.md) | A prompt to paste into any chat |
| [Comparing A and B](skills/liftprobe/references/measurement.md) | Input format, verdicts and calculation |
| [Review of first and final results](skills/liftprobe/references/session.md) | How one conversation is compared |
| [Mechanisms](skills/liftprobe/references/mechanisms.md) | The contract, the Stop hook and other fixes |
| [Trials](skills/liftprobe/references/trials.md) | Measuring a skill, agent or hook change |
| [Use in CI](docs/ci.md) | Exit codes and pipeline steps |
| [Diagnosis](skills/liftprobe/references/diagnosis.md) | Worked cases |
| [Changelog](CHANGELOG.md) | What changed in each version |

## Contributing and support

Questions, bug reports and ideas go to [issues](https://github.com/revo1290/liftprobe/issues/new/choose). See [contributing](CONTRIBUTING.md), the [code of conduct](CODE_OF_CONDUCT.md) and the [security policy](SECURITY.md).

## License

[MIT](LICENSE)
