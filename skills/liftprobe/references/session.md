# First and final result in one conversation

Compare the first result the assistant **delivered** with the latest one. Plans, progress notes and drafts marked as unfinished do not count. If the first result is not visible, review the final one only.

Grade the original requirements at both points, each from its own evidence.

| First | Final | Call it |
| --- | --- | --- |
| met | met | kept |
| not met | met | fixed |
| unknown | met | newly verified. It may have been fine from the start. |
| met | not met | worse |
| not met | not met | still failing |
| unknown | not met | failure found |
| met | unknown | met at first, now unverified |
| not met | unknown | failed at first, fix unverified |
| unknown | unknown | unverified |

Requirements the user added or changed later go on their own list with their current grade. Meeting a new request is not rework.

Then look at what the user had to say between the two results, and pick the correction that could have been avoided.

- The requirement was already in the first request: add a check before delivery.
- The user supplied a missing file or value: supply it at the start next time.
- The user changed their mind: nothing to fix.

Something that got worse comes before something that never worked. Include one item that already works in the test of your change.

## JSON

```json
{
  "version": 1,
  "mode": "session",
  "checks": {"rows": 4, "has_date": true, "time_ms": {"max": 500, "requires": "rows"}},
  "first": {"rows": 4, "has_date": false},
  "final": {"rows": 3, "has_date": true, "time_ms": 311},
  "added": {"bom": {"check": true, "value": true}},
  "events": ["feedback", "scope_change"]
}
```

Checks use the format in [measurement.md](measurement.md). An observation left out or set to null is unknown. Here `time_ms` stays unknown because it was measured on 3 rows. `added` and `events` are optional. Events are `feedback`, `new_input`, `scope_change`, `self_check` and `access_change`. They are a record and do not explain the result.
