# Diagnosing an observed gap

Follow the path to the **first supported interruption**. Pick one change with observable consequences. If the evidence admits several causes, choose a probe that distinguishes them.

| Evidence | Candidate intervention | Falsifiable check |
| --- | --- | --- |
| Success condition absent, plausible answers differ | Add one example or a boundary to the request | Try an unseen boundary and preserve an easy case |
| Source exists, trace shows a different revision | Bind the relevant source or excerpt by revision | Verify each disputed fact against that revision |
| Explicit condition ignored despite available evidence | Add a check at the point of completion | Replay the missed case and one previously correct case |
| Required tool is denied | Supply an approved fixture, or mark the result pending an authorized run | Check the resulting artifact independently |
| Tool executed successfully, final claim contradicts it | Require claims to point to the actual result | Check a known failure remains visible |
| Output ends at a recorded length limit | Reduce unrelated context or split one deliverable | Keep the same budget and verify the last required item |
| Same input sometimes fails | Repeat in fresh contexts before proposing a root cause | Report per-case pass counts, including failed attempts |
| Full success with no evidence of wasted effort | Preserve the setup | Optionally test a harder held-out case |

**Feature checks.** Distinguish support by the model, exposure by the host, permission in this task, use in this run, and verified benefit. A supported feature may never reach the model. Use actual session metadata, visible settings or a user-supplied capability description. For model-specific advice require current official documentation or observed support in the target setup. Qualify uncertain suggestions and give a manual fallback. Never recommend increasing permissions as a default fix.

**Data types.** Define success for the output actually available.

- Code agent — check public behavior before implementation detail. If a test cannot run, a plausible patch alone leaves runtime behavior unknown.
- Research or writing — check cited sources, requested distinctions and constraints. For a subjective preference, use blinded review against a stated rubric and acknowledge disagreement.
- Image or video — use the brief, rendered artifact and human review or recorded measurements. Do not infer visual compliance from a caption alone.
- Speech or transcription — use a reference transcript or consented listener judgments. Keep language and recording conditions fixed. Separate fidelity from subjective style.
- Retrieval or embeddings — use known relevant IDs and an agreed per-query ranking metric. Freeze corpus, labels and cutoff. Report threshold pass rates separately from raw metrics.
- Prediction or classification — compare against held-out labels for the same examples. Check critical subgroups independently. Do not turn a threshold count into a continuous metric.

**Attribution.** Label a constraint, a failure of execution, and a proposed fix separately. Neither a correct answer nor a failed one reveals unused capacity. A different model can be a separate target of review, never the ceiling of the first.

**Example.** The request asks for a fix and a regression test. The diff contains a test, but the tool log says execution was blocked. Count test presence as pass. Mark the behavioral fix unknown. Keep the test. Suggest obtaining the result of this specific test in the approved CI environment. Avoid scoring a tool choice or claiming the fix failed.
