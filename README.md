# LiftProbe

**Get more from the model you already use.**

[日本語](README.ja.md) · [Try in a chat](docs/quickstart.md) · [Measurement rules](skills/liftprobe/references/measurement.md) · [MIT](LICENSE)

Give LiftProbe a request and the result you got. It shows which requirements were met, which were missed and what to change next. Bring results from two controlled runs to check whether that change helped.

> **Example** · The agent added a regression test. The shell denied execution. The agent still said the test passed.
>
> **Finding** · Test added ✓ · Behavior unverified · Success claim unsupported.
>
> **Try adding** · “When reporting a passing test, include its name and observed result. If execution was blocked, mark it as unrun and list the remaining checks.”
>
> **Verify** · Keep the same permissions and task. Check that the agent still adds the test and accurately reports the blocked run. Confirm behavior separately in authorized CI.

## Install

From your target project, use the [Skills CLI](https://github.com/vercel-labs/skills) with a local checkout.

```sh
npx skills add /path/to/liftprobe --skill liftprobe
```

Or copy the skill manually using the steps below.

If you received the release bundle, run `git clone liftprobe-v0.2.0.bundle liftprobe` and `cd liftprobe`. Otherwise start at the checkout root.

Copy the **whole** [skill folder](skills/liftprobe) into the target project's skills directory. Use one location per client. The shell examples below protect an existing installation and assume the target is the current checkout. Substitute the target project path when installing elsewhere.

```sh
# Codex, Gemini CLI or compatible GitHub Copilot clients
mkdir -p .agents/skills
test -e .agents/skills/liftprobe || cp -R skills/liftprobe .agents/skills/

# Claude Code
mkdir -p .claude/skills
test -e .claude/skills/liftprobe || cp -R skills/liftprobe .claude/skills/
```

After a task, invoke `$liftprobe` in Codex or `/liftprobe` in Claude Code, or select LiftProbe in your client and ask:

> Review this task. Where did the agent lose quality? Give me one change I can paste into the next request and a way to test it.

For plain chat, paste the [short prompt](docs/quickstart.md). Responses follow the user's language. The scorer's text output is in English.

## Find the error hidden by the totals

In this [synthetic CSV session](examples/session.json), the user asked for 10 rows with integer amounts in at most 500 ms. Later they requested a BOM too. **Both deliveries pass two original checks.** The second one loses a row.

| Requirement | First | Revised | Finding |
| --- | --- | --- | --- |
| Header | Correct | Correct | Preserved |
| Integer amounts | No | Yes | Recovered |
| Data rows | 10 | 9 | Regression |
| Time for 10 rows | No measurement | 430 ms for 9 rows | Unverified |
| BOM | Added later | Present | Track separately |

**Next change** · “Before returning the CSV, check that it still contains ten data rows excluding the header. Recheck integer amounts and BOM, then time that ten-row export.”

The [session format](skills/liftprobe/references/session.md) keeps revisions separate from independent A/B runs. The optional [CI gate](docs/ci.md) detects regressions on matched experiments.

## What gets measured?

| Available evidence | What LiftProbe returns |
| --- | --- |
| Prompt or configuration only | A proposed check and a concrete edit. No outcome score. |
| One result or trace | Pass, fail and unknown per requirement, evidence, a likely bottleneck and one experiment. |
| Multiple revisions | Original vs final checks, recoveries, regressions and later scope. |
| Matched A/B results | Success counts, percentage-point difference, regressions and observed coverage. |
| Unknown snapshot or unequal controls | Separate observations and the reason for withholding an improvement estimate. |

### A change can help and still need work

Here is the **synthetic** [API fixture](examples/api.json). Each case has one attempt per variant.

| Case | A · current | B · added verification instruction |
| --- | --- | --- |
| Create | Pass | Pass |
| Duplicate | Fail | Pass |
| Missing ID | Fail | Pass |
| Empty ID | Pass | Fail |
| Concurrent create | Fail | Fail |
| **Total** | **2/5** | **3/5** |

B gained **20 percentage points**. Two cases improved, one regressed and one failed in both. Check the empty-ID handling before adopting B. Keep concurrent requests in the suite.

A passed **2 of the 4** cases that at least one variant passed. With repeats, a case must pass every attempt in a variant to count toward coverage. This deliberately strict fraction describes the chosen examples. The union can mix incompatible wins. It cannot establish a model's maximum ability. The fraction is undefined when neither approach covers any case.

## Run the optional scorer

Python 3.10+ and the standard library are sufficient. The skill can also work from visible evidence without Python.

```sh
python3 -I skills/liftprobe/scripts/liftprobe.py examples/session.json
python3 -I skills/liftprobe/scripts/liftprobe.py examples/api.json
python3 -I skills/liftprobe/scripts/liftprobe.py examples/retrieval.json --json
python3 -I skills/liftprobe/scripts/liftprobe.py - < examples/image.json
python3 -I skills/liftprobe/scripts/liftprobe.py examples/unmatched.json
```

The CLI grades supplied measurements. It makes no model calls and sends no telemetry. The scorer identifies one next step by rule. The agent uses the surrounding evidence to turn it into a precise change. See the [JSON contract and experiment design](skills/liftprobe/references/measurement.md) before preparing your own run. Start from a fixture, use redacted data in `local/`, and include failed attempts. Never commit actual user histories.

## Model and host compatibility

- **Target** · Any system with observable results can be assessed. Text, code, images, audio, retrieval and prediction can use the same protocol with different checks. For raw media, supply a verified measurement or a human judgment if your evaluator cannot inspect the artifact.
- **Evaluator** · Use an instruction-following agent that can load the skill or read the prompt. Results depend on the evidence and evaluator. No model identifier is required for a one-off review.
- **Integration** · LiftProbe ships no provider SDK, log collector or model runner. Matching metadata is supplied by the operator. Hosted clients may process your inputs according to their own policies. Redact sensitive material before sharing.
- **Scope of verification** · The included examples are deliberately synthetic. Client paths below follow official documentation. The project does not claim live testing on every client or model.

## Related work and sources

[Prompt Sensei](https://github.com/chengzhongwei/Prompt-sensei) offers prompt coaching. [Promptfoo](https://www.promptfoo.dev/docs/) runs evaluations across providers. LiftProbe focuses on turning a missed requirement into a single change and checking its impact on the same model. Its coverage calculation is a project convention.

- [Agent Skills specification](https://agentskills.io/specification) and [skill evaluation guide](https://agentskills.io/skill-creation/evaluating-skills)
- [OpenAI evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices) and [Anthropic on evaluating agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- Host documentation for [Codex](https://developers.openai.com/codex/skills/), [Claude Code](https://code.claude.com/docs/en/skills), [Gemini CLI](https://geminicli.com/docs/cli/skills/) and [GitHub Copilot](https://docs.github.com/en/copilot/concepts/customizations/agent-skills)

Run `python3 -m unittest discover -s tests -v` before contributing. See [contribution guidance](CONTRIBUTING.md).
