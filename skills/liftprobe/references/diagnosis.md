# Worked cases

Each row is a gap, the step in [SKILL.md](../SKILL.md) section 4 where it broke, and a change that targets it.

| What the record shows | Step | Change to try | Sign that it worked |
| --- | --- | --- | --- |
| Dates came as 3/4/25. The user wanted 2025-03-04 but had not said so. | 1 Request | "Write dates as YYYY-MM-DD, for example 2025-03-04." | New rows with a day above 12 also use that form |
| The answer quotes v2 of the spec. The task was about v3. | 2 Information | Attach v3, or name its path and revision | Every quoted clause exists in v3 |
| The test command was denied. The reply says the tests pass. | 5 Reporting | "Paste the last line of the test output, or write 'not run'." | A blocked run is reported as not run |
| Test access was denied. The reply says so. | 3 Access | Run that named test in the CI that has access | A CI result for that test |
| The request says "follow our naming rule". The rule was never attached or found. The reply says it was followed. | 2 Information, then 5 | Paste the rule or two correct examples | Each renamed item points to the rule or an example |
| "6 passed", then the code was edited again. The reply says all tests pass. | 5 Reporting | "Run the tests after your last edit and paste the last line." | The reported run is newer than the last edit |
| The build log shows an error, but the command ended in `; echo done` and exited 0. | 5 Reporting | "Report the build's own exit status and any error lines." | A failing build is reported as failing |
| "Integer amounts" was in the request. The file has decimals. | 4 Execution | "Before sending the file, list any amount with a decimal point and fix it." | None remain, and the row count is unchanged |
| The output stops in the middle of item 14 of 20, at the length limit. | 3 Access | Ask for items 1-10 and 11-20 separately | Item 20 is complete |
| The same input passes in some runs only. | Not known yet | Compare a passing and a failing run. Find the first step that differs. | The difference shows up again in new runs |

The table gives the wording of each change. SKILL.md section 5 says where to put it.

| What the record shows | Step | Change to try | Sign that it worked |
| --- | --- | --- | --- |
| The request had six conditions. The result meets five. | 4 Execution | A contract with one check per condition | The gate fails while any one is unmet |
| A failing test was edited until it passed | 4 Execution | `"protect": ["tests/**"]` in the contract | The gate names the edited test |
| Asked to fix one function, the reply also renamed others | 4 Execution | `allow` with the files the task needs | The diff stays inside them |

A feature can be supported by the model, missing from the app, blocked by permissions, or available and unused. These need different changes, so find out which one it is. Never suggest wider permissions as the default. Not using a feature is only a problem if the result suffered.

For advice about a specific model or product, rely on its current documentation or on what this session shows. Otherwise give a change that works anywhere.

## What counts as evidence

- **Code:** test output or observed behavior. A plausible diff leaves behavior unknown.
- **Research and writing:** the cited source, opened and read. For taste, the user's judgment against a stated criterion.
- **Images and video:** the rendered file, measurements or a reviewer. The prompt or a caption does not show what was drawn.
- **Speech and transcripts:** a reference transcript, or listeners. Judge accuracy and style separately.
- **Search and embeddings:** known relevant items per query, with a fixed corpus and cutoff.
- **Classification:** labels that were not used to write the prompt. Check important subgroups separately.
