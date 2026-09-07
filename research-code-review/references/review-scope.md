# Scope, Git evidence and optional parallel review

## Capture without changing the experiment

Read applicable repository instructions. Use these read-only commands as appropriate; do not fetch, switch branches, stash, reset or alter the index just to review.

```bash
git rev-parse --show-toplevel
git status --short
git rev-parse --verify HEAD
git diff --no-ext-diff --no-textconv --stat
git diff --no-ext-diff --no-textconv --
git diff --no-ext-diff --no-textconv --cached --
git ls-files --others --exclude-standard
```

Current changes normally include staged, unstaged and relevant untracked source/config files; read untracked files directly. Do not open large checkpoints, caches or binary datasets as text. Index and working-tree edits can offset one another: inspect both deltas and evaluate the final working-tree behavior with `git diff --no-ext-diff --no-textconv HEAD --` when HEAD exists. Do not report an intermediate staged bug as present in the working tree; label index-only findings if staged review is requested. Unborn repositories still permit working/index inspection without HEAD.

For a specified staged review, read indexed content (`git show :path/to/file.py`) and necessary matching context. For a commit, first resolve the user ref with `git rev-parse --verify 'REF^{commit}'`, then `git show --format=fuller --no-ext-diff --no-textconv COMMIT --`; inspect the parent and committed file contents, not unrelated working files. Use actual resolved refs in commands, properly quote paths, and end options before paths with `--` where supported.

For branch changes, resolve the local base/head refs and `git merge-base BASE HEAD`; review `git diff --no-ext-diff --no-textconv MERGE_BASE HEAD --`. For an explicitly requested snapshot-to-snapshot comparison use those two snapshots directly. Do not silently choose merge-base semantics for a snapshot comparison. For merge commits inspect parents and explain the selected comparison. Prefer an evident local branch base; ask only if ambiguity changes the review. Report unavailable refs rather than silently fetching.

Read necessary unchanged callers, helpers, configs and specifications from the snapshot whose behavior is being assessed, just as for changed files. A normal filesystem read shows the working tree, which can differ from both the index and historical commits. Use the committed target for post-change behavior and its selected parent/base for pre-change behavior; a branch range's merge base is not its post-change target. For staged review use indexed content, including unchanged context. The forms below are templates: substitute resolved commit IDs and repository-relative paths, quoting each complete revision/path argument.

```bash
git show 'TARGET_COMMIT:path/to/helper.py'
git show 'BASE_COMMIT:path/to/helper.py'
git show ':path/to/helper.py'
```

Apply the same snapshot discipline to history/provenance queries, e.g. `git log TARGET_COMMIT -- path` or `git blame TARGET_COMMIT -- path`. If only working-tree or external context is available, label its origin and explain the missing historical evidence rather than attributing it to the reviewed snapshot. Never check out an old revision into the live experiment to obtain this context.

A changed invocation can expose a pre-existing helper defect; explain that causal path. A wholly pre-existing unrelated defect is outside a diff review; an exceptional serious existing blocker must be clearly separated rather than misattributed to the patch.

In non-Git projects, do file/full audits and state that no revision could be pinned. Never fabricate a diff or line number. Account internally for reviewed/skipped files and experiment stages; explain material exclusions in the report.

## Optional parallel reviewers

If available and permitted by the active environment, a broad audit can use independent reviewers for (1) data lineage and claim compliance, (2) metrics and inference, and (3) training/Lightning/DDP. A narrow diff generally needs no delegation. Run the same passes sequentially if delegation is unavailable or disallowed.

Share the exact scope/revision, raw claim/config locations, relevant reference paths, known environment versions and review-only boundary. Each reviewer must read its relevant references and necessary cross-module context. Give a bounded question and ask for evidence, trigger, impact, confidence and uncertainty. Do not request generic style or architecture review or prescribe a model unavailable to the host.

The primary reviewer owns full-chain coverage, rechecks every proposed finding, reconciles contradictions, deduplicates root causes and applies the same confidence/severity filter. Do not mechanically forward every subagent claim. Delegation never authorizes writes, external review comments or additional GPU work.
