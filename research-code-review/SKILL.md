---
name: research-code-review
description: >-
  Scientific deep learning code review for PyTorch and PyTorch Lightning projects,
  focusing on experimental correctness, data leakage, evaluation integrity,
  reproducibility, distributed training, metrics, and scientific validity.
  Use for review my training code, review this experiment, check my pytorch
  lightning code, review this deep learning project, 检查训练代码、检查实验代码、
  检查有没有数据泄漏、检查评测代码、检查这个项目能不能开始跑实验、检查论文实验代码、
  检查 EER/AUC 是否算对、检查 DDP. Supports git diff, file, full-project, pre-run,
  and evaluation audits, especially audio deepfake detection and ASVspoof.
  Not a general code-style review.
---

# Research Code Review

The primary purpose of this skill is not code cleanliness. It is to determine whether the implementation can invalidate, distort, inflate, or make scientific experimental results irreproducible.

Review along two axes: **Implementation Correctness** and **Experiment/Specification Compliance**. Prioritize correctness, scientific validity, evaluation integrity, data leakage, metric correctness, reproducibility, distributed correctness, numerical stability, and training/inference consistency. The practical question is whether days of GPU work would produce results the author can trust in a paper.

## Operating boundary

**REVIEW ONLY by default.** Change source or configuration only when the user explicitly requests fixes (`fix`, `修改`, `帮我改`, `apply the fixes`). Review authorization does not authorize commits, external comments, or publishing results. Follow project instructions and preserve all existing work.

Never delete checkpoints, clean outputs, alter datasets, regenerate splits, overwrite configs, install or upgrade project dependencies, or launch long training runs for a review. Small static checks, existing focused tests, CPU metric checks, and a tiny forward pass are appropriate after checking their side effects. Avoid GPU use by default; substantial GPU time needs explicit authorization. `fast_dev_run` is not automatically harmless: callbacks, downloads and dataset setup may still write or allocate heavily.

Use an isolated temporary directory for any necessary diagnostic files and caches; remove only files you created when done. Do not modify production code for a proof. If verification needs unavailable data, hardware, permissions, or packages, continue static review and record the specific limitation.

## 1. Understand the experiment

Select a provisional scope using §2 before detailed inspection. Read applicable repository instructions (`AGENTS.md`, and `CLAUDE.md` when relevant to the host/project), README, experiment notes, paper/method draft and protocol before interpreting implementation. Within that scope, locate resolved configs, train/evaluate/infer entrypoints, LightningModule/DataModule or plain PyTorch loops/loaders, datasets, loss, metrics, callbacks and checkpoint consumers. Use `rg --files` and `rg` to navigate; keyword matches are leads, never findings.

Build an internal evidence map with file/line anchors:

- Task and scientific claims; training, validation and test populations; split/grouping unit.
- Training, evaluation and inference entrypoints and effective config overrides.
- Label mapping, positive class, score direction, evaluation unit and reported metric definitions.
- Checkpoint-selection metric, reporting metric, threshold/calibration fitting population.
- Actual checkpoint loaded, devices/strategy, precision and relevant package versions.

Resolve answers from code and artifacts first. Ask only for information that materially prevents a conclusion, while continuing independent checks. Missing paper text limits claim-compliance review; it does not prevent implementation review. Distinguish documented claims from assumptions and do not infer misconduct from code.

## 2. Pin the scope

Select the mode from the user's request and conversation context, not merely the existence of a dirty worktree. Explicit scope takes precedence: changes/commit/branch → Diff Review; named files → File Review; evaluation/metric correctness → Evaluation Audit; readiness for a costly run → Pre-run Audit; whole project/experiment → Full Research Audit. A narrower explicit scope can carry a focus, e.g. a named `test.py` review with evaluation emphasis. Before detailed review, state the chosen mode, revision/files or experiment boundary, and material exclusions in one sentence. Announce any later scope change.

For a vague request such as “看看我的代码,” use an already established file/change/experiment target. If none exists, briefly inspect project entrypoints and available changes to orient the review. Default an otherwise unqualified project-level request to Full Research Audit; do not silently substitute a diff review. Ask only if unresolved ambiguity would materially change the intended scope; a missing input or an empty diff does not authorize expansion.

| Mode | Trigger and required scope |
|---|---|
| Diff Review | Current changes, staged changes, commit or branch. Read [review-scope.md](references/review-scope.md); inspect the requested diff plus necessary unchanged callers/configs. Report introduced or exposed defects and identify any pre-existing blocker separately. |
| File Review | Named files plus necessary inputs, consumers, loss, dataset, metric and config dependencies. Do not silently broaden to the entire repo. |
| Full Research Audit | Entire project/experiment: trace data → preprocessing → model → loss → training → validation → checkpoint → test → metric → reporting. Account for each stage as reviewed or unavailable. |
| Pre-run Audit | Prioritize failures discovered only after hours/days: checkpoint and monitor timing, validation, logging, DDP, metric state, resume, seeds, memory, output paths and resolved experiment config. Then inspect the full chain relevant to the planned run. |
| Evaluation Audit | Trace checkpoint → model config → preprocessing → inference → ID/score/label alignment → aggregation → metric → final reported number, including independent inference scripts. |

Honor explicit severity filters, such as P0/P1 only. Record the actual revision/config and scope; an empty diff is an empty diff, not permission for a full audit.

## 3. Load relevant references and trace the chain

Read selected references fully before applying them; do not load unrelated specializations. A full Lightning/audio audit normally needs all applicable domain references. Checklists guide internal investigation, not a final checklist dump.

| Reference | Read when |
|---|---|
| [pytorch-lightning.md](references/pytorch-lightning.md) | Lightning modules, DataModules, optimization, hooks, log/callback/checkpoint lifecycle. |
| [training-inference.md](references/training-inference.md) | Loss, gradients, freezing, AMP/CUDA numerics, inference parity, memory or pre-run stability. |
| [metrics-evaluation.md](references/metrics-evaluation.md) | Any validation/test score, self.log, TorchMetrics, EER/AUC/F1/AP/Accuracy, a-DCF or t-DCF. |
| [data-leakage.md](references/data-leakage.md) | Splits, datasets, fitted preprocessing, augmentation, data lineage or leakage claims. |
| [distributed-training.md](references/distributed-training.md) | DDP/multi-GPU, samplers, collectives, metric synchronization or distributed outputs. |
| [reproducibility.md](references/reproducibility.md) | Seeding, experiment identity, resume, config provenance or rerun claims. |
| [scientific-validity.md](references/scientific-validity.md) | Test independence, paper/protocol claims, ablations, baselines, unknown-condition claims or reporting. |
| [deepfake-audio.md](references/deepfake-audio.md) | Audio/voice, deepfake detection, ASVspoof, cross-dataset/source/speaker/attack protocols. |
| [review-scope.md](references/review-scope.md) | Git scope mechanics or optional parallel reviewers. |
| [findings.md](references/findings.md) | Writing findings, choosing verification probes or calibrating false-positive filtering. |

Version-dependent claims require the actual project environment and installed source/lock evidence first, then matching official documentation when necessary and accessible. Do not install packages merely to resolve behavior or substitute current `stable` docs for an older runtime. If declared and installed versions differ, identify which executed the experiment; otherwise qualify the conclusion.

## 4. Validate candidate findings

For each candidate, establish the reachable path, triggering configuration/input and violated contract. Read callers and consumers, inspect configs/history/tests, and actively seek a valid interpretation before accepting it. Use small deterministic counterexamples or protocol comparisons when useful. Label observed execution separately from a proposed verification; never claim an unrun test passed.

Report only material defects with **confidence >= 0.80**, on a 0–1 scale. Confidence measures evidence for the defect, not severity or imagined impact size. Discard disproven candidates, merge duplicate root causes and avoid cascades of findings about the same bug. Continue through the agreed scope after finding a serious defect; do not fill a quota or truncate distinct high-confidence serious issues to an arbitrary count.

Unresolved consequential questions may appear under `Needs Verification` (normally no more than three), with the missing evidence, potential consequence and smallest decisive check. They are not formal findings and cannot alone establish FAIL.

## 5. Severity

Choose severity from the demonstrated impact and affected experiment, not a keyword.

| Level | Meaning and typical evidence |
|---|---|
| P0 — Scientific Invalidity / Critical | Core experiment or conclusion is invalid: substantial train/test contamination, test-driven checkpoint selection invalidating the claimed held-out evaluation, protocol joined to wrong files, wholly inverted labels or fundamentally invalid primary metric. Establish reach and consequence. |
| P1 — Major | Likely substantial change to primary results: wrong EER/AUC or score direction, rank-local nonlinear metrics averaged, wrong checkpoint tested, test-tuned operational threshold, materially inconsistent preprocessing. Escalate to P0 when evidence shows core claims are invalid. |
| P2 — Moderate | Results, reproducibility or stability affected under concrete conditions: incomplete claimed resume, worker randomness errors, weighting/sampler errors at particular batch/world sizes, evidenced AMP failure. State the trigger. |
| P3 — Minor but Material | Demonstrable effect on runtime, memory or experiment reliability without usually altering the central conclusion. No style nits. |

## 6. Report

Lead with findings sorted P0 → P1 → P2 → P3, then descending confidence. Write explanations in the user's language; keep severity codes and the assessment dimension/status labels below in English for consistent comparison. Each finding must contain:

```text
[P1] Concrete defect and consequence
File: path/to/file.py:183-190 (smallest explanatory range; actual reviewed revision)
Evidence: reachable code/config facts, with supporting caller/spec locations.
Problem: the violated computational or experimental contract.
Scientific/experimental impact: affected metric, selection, comparison or claim;
state the triggering conditions and avoid inventing measured effect sizes.
Recommended fix: the smallest correction consistent with the protocol.
How to verify: concrete inputs, action and expected invariant; say if not run.
Confidence: 0.99
```

Use accurate file/line locations; anchor deleted code to its base revision. A finding about claim compliance cites the claim and conflicting implementation. Examples are in [findings.md](references/findings.md).

If no important high-confidence issue is found, use the corresponding statement:

- English: `No high-confidence correctness or scientific-validity issues found in the reviewed scope.`
- Chinese: `在本次审查范围内，未发现高置信度的正确性或科学有效性问题。`
- Other languages: a faithful translation preserving the confidence and scope qualifiers.

If the user restricted severity, qualify that statement with the filter; do not imply lower severities were absent.

Then provide a concise scoped assessment:

```text
Scientific Validity: PASS / PASS WITH CONCERNS / FAIL / NOT REVIEWED
Evaluation Integrity: PASS / PASS WITH CONCERNS / FAIL / NOT REVIEWED
Data Leakage Risk: PASS / PASS WITH CONCERNS / FAIL / NOT REVIEWED
Reproducibility: PASS / PASS WITH CONCERNS / FAIL / NOT REVIEWED
Distributed Correctness: PASS / PASS WITH CONCERNS / FAIL / NOT REVIEWED
Training & Numerical Correctness: PASS / PASS WITH CONCERNS / FAIL / NOT REVIEWED
```

PASS means the relevant paths/evidence within the stated scope were examined without material findings or consequential unresolved questions; it is not proof of universal correctness. Use NOT REVIEWED for any dimension with no substantive assessment, or not applicable to the scoped experiment (e.g. no DDP), and state why. Use PASS WITH CONCERNS for bounded confirmed defects, substantive but partial coverage, or consequential unresolved questions after investigation. Identify the missing coverage or link the Needs Verification item; a potential P0/P1 issue must remain explicit as unresolved, not appear as a minor caveat. FAIL requires an established failure of that dimension, not merely unavailable tests. Every non-PASS status needs a short reason in the user's language.

Map each reported finding to its affected assessment dimension(s); none of those dimensions may be PASS or NOT REVIEWED. Training & Numerical Correctness covers loss, optimization, freezing, precision and training-run stability; Evaluation Integrity covers inference/score/reporting correctness. A finding can affect several dimensions, but a local training defect does not automatically establish that the paper's scientific claims are invalid.

Finish with important `Needs Verification` if any, `Reviewed scope` (mode, revision/files/config, actual probes) and `Not reviewed / remaining uncertainty` (data/protocol/hardware/paths unavailable). A clean diff or passing unit tests cannot certify the whole experiment. Do not output an optimizer/dataloader checklist or an unqualified “ready to publish.”

## False-positive discipline

- Do not report best-practice deviations, optimization opportunities, absent comments/docstrings/type hints, long functions, naming, formatting, abstractions or Pythonic preferences unless a concrete experimental/resource/reliability defect follows.
- Trace implementations instead of guessing from function or metric names. Never assume bonafide/spoof labels or positive class.
- Never assume a Lightning version's defaults, `sync_dist=True` proves correctness, or ModelCheckpoint implies best weights were tested.
- Different filenames do not establish independent data; overlapping speakers do not by themselves establish invalidity. Tie overlap to the sampling unit and claim.
- Do not mechanically require determinism, treat statistically valid designs as bugs, or invent selection leakage merely because test inference runs during training. Establish feedback into decisions.
- Prefer fewer verified findings to dozens of weak suspicions. Style preferences are never a fallback for an empty report.

## Extension boundary

Add future image/video/multimodal/generative/diffusion/LLM guidance as focused references only when needed. Add its load condition above; preserve the shared evidence, read-only, confidence and scientific-validity contracts. Keep modality rules out of the common workflow unless they apply across domains.
