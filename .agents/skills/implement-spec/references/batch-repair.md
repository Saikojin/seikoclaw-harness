# Batch Repair Protocol for Integration Branches

When integration branch checks fail after merging parallel implementer worktrees, do **not** blindly re-run checks or send every ticket back. Follow this protocol to account for every failure, decide once whether to fix forward or send back, and handle flakes without masking real regressions.

## 1. Account for Every Failure First

Complete this accounting **before** re-running any check:

1. **List every failed test or check** across every CI/test log—not just the first failure a log prints.
2. **List every merged ticket commit** on the integration branch since the base branch (`git log --oneline <base-branch>..HEAD`). For merged worktree branches, inspect the merge commit diff against its first parent (`git diff <merge-sha>^1..<merge-sha>`).
3. **Cross-check every failure against every commit**: identify which ticket commits touch the failing test, the code it exercises, or its dependencies. Finding one clear cause does not clear the other commits—finish the full accounting.
4. **Cross-check against the base branch**: verify whether each failing test already fails on `<base-branch>`. A pre-existing failure on the base branch is not caused by the integration batch.

## 2. Answer Once — Fix Forward vs. Send Back

Once accounting identifies the cause, choose by **what the fix must touch**, not by which ticket caused it.

Here, **code under test** means the production code that makes the project do what the ticket specifies (runtime, build, or shipped artifacts). Tests, fixtures, generated files, contract/check lists, pinned versions, and comments around it are **not** code under test.

### Fix Forward (Default)
Fix forward directly on the integration branch whenever the code under test is right and the fix is small and clearly right:
- **Integration collisions**: two tickets pass alone and fail where they meet (e.g., a new lint/check flags a file another ticket added, a generated file is stale after merging, or an import moved in one ticket is still referenced in another).
- **Stale tests/fixtures/metadata**: a single ticket's code under test is right per its spec/ticket, but it left tests, fixtures, generated files, or contract lists out of date.
  - Verify from the ticket/commit message that the new behavior is intended. If you cannot tell whether the test or the code is wrong, **send it back**.
  - Updating test expectations to match intended behavior is a fix; weakening, skipping, or deleting a test is **not**.
- Build the fix on top of the integration branch tip (`HEAD`), verify the full check suite passes, and keep commit history clean.

### Send Back
Send a ticket back to its **implementer subagent** only when:
- Its **code under test** must change,
- A **design decision** is needed that only the ticket's implementer or spec owner can make, or
- The fix is **non-trivial**.

When sending back:
- State the exact failing checks, what the ticket broke, and any checks that were cancelled or never ran so the implementer verifies those too.
- **Avoid ping-pong**: check if the ticket was already sent back for an integration collision. A collision that already bounced once is better fixed forward on the integration branch than sent round again.

### Both at Once
When some tickets must go back and others can be fixed forward:
- Send back the tickets requiring code-under-test changes, and fix forward the remaining integration/test glue on the integration branch once the sent-back work is excluded or re-merged.

## 3. Flake Discipline

Only re-run a failed check for a flake when **both** conditions hold:
1. Full accounting proves **no merged ticket commit** caused the failure, and
2. Evidence shows the failure is **intermittent** (e.g., runner timeout, transient network/port contention, non-deterministic timing unrelated to the diff).

When a flake occurs:
- **File an owned follow-up defect** naming the flaky test, the evidence, and its owner (app, test, or runner).
- **NEVER** add `sleep`s, add retries, or skip/weaken tests to make the integration branch pass.
- If a rerun passes on the integration branch and no code under test needed changes, record the evidence and proceed; if code under test *must* change, fix forward or send back regardless of what a rerun says.
