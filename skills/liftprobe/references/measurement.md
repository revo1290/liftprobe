# Same-model measurement

## Decide before collecting results

Choose a representative set of tasks. Freeze inputs, acceptance checks, grading method, model revision, host, tools, permissions, decoding settings and budget. Pick one factor to vary (e.g. the instruction to run a specific test). Exclude only that factor from the fixed environment. Predeclare trial count, include all attempts, and use independent fresh sessions. Alternate or randomize which variant runs first. Never use the answer key in either prompt.

Record the source of evidence. Prefer deterministic checks against an artifact. For subjective checks blind a reviewer to variant labels, define a rubric, and flag unresolved disagreement as unknown. Treat a judge's own answer as provisional. Count an observed timeout against an explicit deadline as a failure. Treat missing telemetry as unknown. Preserve safety constraints in both variants. Track cost and duration separately where available. Do not declare a winner on quality alone when a critical constraint regresses.

## Offline JSON format (version 1)

Use UTF-8. Run `python3 -I scripts/liftprobe.py - --json` from the skill directory to read stdin. Omit `--json` for a short English summary. One JSON file represents one experiment.

```json
{
  "version": 1,
  "baseline": {"model":"example@1","environment":"fixture-v1","budget":"20s","variant":"current request"},
  "candidate": {"model":"example@1","environment":"fixture-v1","budget":"20s","variant":"add output contract"},
  "cases": [{
    "id": "export",
    "checks": {
      "type": {"equals":"csv"},
      "time_ms": {"max":20000},
      "content": {"review":"All requested fields present in the exported file"}
    },
    "baseline": [{"type":"csv","time_ms":5000,"content":{"pass":false,"evidence":"Missing date column"}}],
    "candidate": [{"type":"csv","time_ms":6000,"content":{"pass":true,"evidence":"Header has date and amount"}}]
  }]
}
```

- For a single condition omit both the top-level and per-case `candidate` fields.
- Each arm requires `model` (pinned target identifier), `environment` (frozen setup ID), `budget` (same allowed resources) and `variant` (value of the one changed factor). Use null for any unknown metadata, including moving model aliases without a known snapshot. Matching labels are operator attestations. The scorer cannot verify labels or detect unreported differences.
- Use unique case IDs, nonempty check names and at least one recorded trial per arm per case. Use null for missing observations. Every trial must include exactly the declared checks. Do not omit failed trials.
- Each check takes one operator. `equals` uses an exact string, boolean or finite number. `min` and `max` use inclusive numeric bounds. `review` requires a criterion and an observed object with boolean `pass` and nonempty `evidence`, or null. Human- or tool-produced measurements work for any modality. Do not include raw secrets in evidence, IDs or output.
- The scorer reads only the specified file or stdin. It does not invoke models, parse raw media, infer correctness from a log, or execute content. It prints case/check names, never raw observations or review evidence. Keep sensitive values out of identifiers. Invalid input exits 2. Valid but incomparable data yields `comparison: null` and nonempty `blockers` for paired input.

## Interpret

- One trial succeeds when **all** checks pass. A known failure wins over unknowns, otherwise an unknown makes the trial unresolved. Show counts. Suppress an arm's rate if it contains any unknown observation.
- Compare only equal non-null fixed metadata, distinct non-null variants, complete observations and the same positive trial count everywhere. If one of these conditions fails, keep separate observations. When there is no B, no uplift is defined. For unstructured data manually enforce these checks, including task and rubric identity.
- Report rates as successes divided by total trials per arm and the difference B minus A in percentage points. For each case compare pass counts, including changes that do not reach all-pass. Report regressions even if net gain is positive. Check individual criteria with fewer passes even if a different failure already blocked the whole case.
- Separately form sets A and B of cases passing **every** trial in each arm. Show `|A| / |A ∪ B|` as a count of cases already covered among those covered by either approach. Always show neither and the absolute success counts. Empty union means undefined. With one trial say "passed once". With repeats this is strict observed consistency, not a population reliability estimate. Never compare this fraction across different repeat counts or suites.
- A union can combine mutually exclusive wins. It is neither a single achievable configuration nor a model ceiling. No significance claims or extrapolation. Confirm promising changes on fresh, held-out cases with a new predeclared run.

## Conditional checks, actions and automation

- A check can include one prerequisite, for example `"time_ms": {"max": 500, "requires": "row_count"}` with `"row_count": {"equals": 10}`. If the prerequisite fails or is unknown, the dependent result is unknown even if a value was supplied. The output records `blocked_by`. Use a check name from the same set of original checks. Chains, cycles and prerequisites on newly added checks are unsupported. If a prerequisite cannot be represented, record null for an inapplicable measurement.
- Common floating aliases ending in `-latest`, `:latest`, `/latest` or `@latest` are treated as unknown snapshots. Other aliases still need operator verification.
- The `next_step` field gives one rule-based suggestion with an affected case or check where available. Check the evidence before applying it. It cannot determine the cause. Ties use input order.
- With `--gate`, exit 0 means comparable with no observed regression, 1 means fewer successful trials on any case or individual check, 2 indicates invalid input or invocation, and 3 means no eligible comparison. A regression-free result can still contain persistent failures. Without `--gate`, valid input always exits 0.
