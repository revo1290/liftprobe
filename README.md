# LiftProbe

An Agent Skill that reviews a finished AI task, finds where it went wrong and gives you one thing to change next. It includes a scorer that checks whether a prompt edit really helped on the same model.

[日本語](README.ja.md) · [Try it without installing](docs/quickstart.md) · [Comparing A and B](skills/liftprobe/references/measurement.md) · [Use in CI](docs/ci.md)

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
> **Next time:** "When you report a test result, paste the command and the last line of its output."
>
> **How to tell it worked:** with the same permissions, the reply says "not run".

If the conversation contains a first and a corrected result, the review also separates what was fixed from what got worse.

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

- It does not say what percentage of the model's ability you used. No record shows that.
- It does not rank different models.
- It does not check that the results you enter are true.
- A review is only as good as the AI running it and the records available.

A review sends its input to the AI service you use. Remove confidential details first.

## Sources

- Evaluation guides: [Agent Skills](https://agentskills.io/skill-creation/evaluating-skills), [OpenAI](https://developers.openai.com/api/docs/guides/evaluation-best-practices), [Anthropic](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- Skill locations: [Claude Code](https://code.claude.com/docs/en/skills), [Codex](https://developers.openai.com/codex/skills/), [Gemini CLI](https://geminicli.com/docs/cli/skills/), [GitHub Copilot](https://docs.github.com/en/copilot/concepts/customizations/agent-skills)
- Related tools: [Promptfoo](https://www.promptfoo.dev/docs/) runs evaluations across providers. [Prompt Sensei](https://github.com/chengzhongwei/Prompt-sensei) coaches prompt writing.

[MIT license](LICENSE). To contribute, see [CONTRIBUTING.md](CONTRIBUTING.md).
