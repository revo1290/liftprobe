# One session, two checkpoints

Use the first **delivered attempt** and the latest delivered result for the same task. Plans, drafts explicitly marked incomplete and progress messages are not attempts. If a checkpoint is absent, review only what exists. Do not reconstruct an unseen first answer.

## What changed?

Freeze the original verifiable requirements. Score each checkpoint from its own evidence. Count pass, fail and unknown at each checkpoint. Split changed or withdrawn requirements from stable ones before comparing. If a check is conditional on the workload or input version, require a matching measurement. A duration at the wrong row count leaves the target unknown. Use null for that observation. Report new requirements separately with their current status. Do not score them retrospectively.

| First | Final | Meaning |
| --- | --- | --- |
| pass | pass | Preserved |
| fail | pass | Recovered |
| unknown | pass | Newly verified, previous behavior unknown |
| pass | fail | Regression |
| fail | fail | Still failing |
| unknown | fail | Failure newly observed, previous behavior unknown |
| pass or fail | unknown | Previously observed, current state unverified |
| unknown | unknown | Still unverified |

Record only visible interventions such as a user reminder, extra source material, self-check, changed access, or changed scope. Do not count a new request as rework. Identify the correction that could have been avoided, without claiming a cause. If the agent saw the first output or extra feedback, the second attempt is not an independent experiment. Never give an A/B lift or model capacity percentage for this history.

## Action

1. Address a consequential regression or persistent failure first. Show the original evidence and the latest evidence. Avoid hindsight when success criteria changed.
2. If the requirement was already clear, put one verification step before delivery. If a necessary input was supplied later, move that input earlier where feasible. If access was blocked, choose an authorized fallback. Do not automatically make the prompt longer.
3. Give the smallest copyable change and a falsifiable check. Include one previously passing item as a guard. If no tooling exists, offer a feasible manual check. If no change is warranted, say so.

## Optional JSON

Use the same checks as [the experiment format](measurement.md). Supply a nonempty set of unchanged checks, and every first/final observation, using null for unknowns. An optional `added` object contains only new checks with final measurements. The optional `events` array contains observed event types in order. Omit it when unknown. An empty array asserts no intervening events. Allowed types are `feedback`, `new_input`, `scope_change`, `self_check`, and `access_change`. This is a descriptive record. It cannot attribute an outcome to an event.

```json
{
  "version": 1, "mode": "session",
  "checks": {"rows": {"equals": 4}, "date": {"equals": true}, "time_ms": {"max": 500}},
  "first": {"rows": 4, "date": false, "time_ms": null},
  "final": {"rows": 3, "date": true, "time_ms": 311},
  "events": ["feedback", "scope_change"],
  "added": {"bom": {"check": {"equals": true}, "value": true}}
}
```

Run the same scorer with this document. The report separates recovered date, regressed rows, newly verified latency, and the extra BOM requirement. Never store raw transcripts or unredacted identifiers for convenience.
