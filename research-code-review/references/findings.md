# Finding examples and verification calibration

These are **synthetic examples**, not findings about the user's project. Paths, lines and configurations below are illustrative; replace them with verified locations and observations during a real review. Each formal finding needs a specific reachable trigger and confidence >= 0.80.

## Example: invalid batch aggregation

### [P1] Validation AUC averages batches and can select the wrong checkpoint

File: `src/detector.py:183-190`; selection consumer: `train.py:74-80`.

Evidence: `validation_step` computes functional binary AUC for each batch and logs that scalar with epoch mean reduction. ModelCheckpoint monitors that epoch value. The configured binary evaluation metric is pooled utterance AUC, and no stateful/global AUC is computed elsewhere.

Problem: batch AUC excludes positive-negative comparisons across batches, so its mean is not pooled AUC.

Scientific/experimental impact: validation AUC and the selected checkpoint depend on how utterances are partitioned into batches, undermining model selection and the reported pooled metric.

Recommended fix: accumulate correctly aligned utterance scores/labels across the epoch and all ranks, account for sampler padding, then compute global AUC; alternatively use a verified stateful distributed implementation of the specified estimator.

How to verify: a mathematical fixture with batch A `(labels=[0,1], scores=[0.1,0.2])` and batch B `(labels=[0,1], scores=[0.8,0.9])` gives AUC 1.0 in each batch but pooled AUC 0.75. Run the actual metric path on this fixture, then compare fixed-checkpoint evaluation at batch sizes 8 and 64 with identical deterministic preprocessing. This example does not claim that the user's implementation was executed.

Confidence: 0.99 when the cited call chain and configured reduction have been established.

## Example: source contamination contradicts a claim

### [P0] Source variants cross the claimed independent train/test boundary

File: `data/make_splits.py:52-60`; claim: `experiments/README.md:14-18`; concrete rows: `protocol/train.tsv:41` and `protocol/test.tsv:87`.

Evidence: splitting assigns derived fake files independently; the inspected manifests place `fake_A1` and `fake_A2`, both carrying source ID `A`, in train and test. The experiment documentation explicitly claims source-independent evaluation. In this synthetic example, full available manifest inspection confirms this is widespread across the primary test population.

Problem: filename-level random splitting does not enforce independence of the source utterance required by the claim.

Scientific/experimental impact: the primary experiment does not measure the stated generalization to independent sources; its result cannot support that claim. The amount of performance inflation is not established by overlap counts alone.

Recommended fix: assign source groups to splits before generating/assigning variants and rebuild the affected experimental results under that protocol. Do not regenerate splits as part of a review-only task.

How to verify: assert source-group disjointness on complete manifests, validate every derived file's source mapping and account for all trial counts; corrected training/evaluation is separate authorized work. A few inspected rows prove overlap but do not establish widespread contamination by themselves.

Confidence: 0.99 given the explicit claim and verified complete lineage evidence. With missing lineage, use Needs Verification; with limited impact, reconsider severity.

## Example: collective hidden inside rank-zero evaluation

### [P1] Rank-zero-only synchronized metric computation can hang validation

File: `model.py:220-225`; metric construction: `model.py:46-49`.

Evidence: the configured DDP path calls `metric.compute()` only under `trainer.is_global_zero`. The inspected installed metric implementation synchronizes nonempty distributed state during compute, while other ranks skip that collective.

Problem: the participating ranks do not enter the same collective sequence.

Scientific/experimental impact: the configured multi-GPU run cannot reliably complete validation and checkpoint selection. It does not establish that the single-GPU metric is wrong.

Recommended fix: let all required ranks participate in metric synchronization, then restrict only output to rank zero; or gather on all ranks and use a genuinely local unsynchronized metric on rank zero.

How to verify: inspect the exact compute synchronization path, then use a bounded existing two-process CPU fixture if supported. Check completion and agreement with a single-process reference. If no process test was run, state that the finding is based on the established collective path and GPU runtime remains untested.

Confidence: 0.95 when strategy, rank guard and version-specific synchronization are verified. Do not report this solely from a rank-zero guard when compute is purely local.

## Small decisive probes

Use only probes relevant to the suspected defect, with temporary artifacts and no production mutations.

| Suspected defect | Independent evidence / expected invariant |
|---|---|
| Batch/rank AUC mean | The two-batch fixture above: 1.0 average versus 0.75 pooled pairwise ranking. |
| Batch F1 mean | Batch counts `(TP=1, FP=0, FN=0)` and `(TP=0, FP=0, FN=1)` give mean F1 0.5 versus pooled F1 2/3. Include true negatives as needed; they do not enter binary F1. |
| Score inversion | With explicitly known positive labels, four perfectly ranked scores give AUC 1; reverse their direction and AUC becomes 0. Validate the real label/score chain before inferring which orientation is intended. |
| DDP population/ID bug | Five unique trial IDs partitioned over two ranks: inspect padding, valid masks and ID-score associations, not only the metric scalar. |
| Stale metric state | Compute/reset between two deliberately different evaluation populations; second result must match standalone computation on only the second population. |
| Inference mismatch | One fixed waveform/checkpoint through validation and standalone inference under the same defined preprocessing; compare features, score direction and utterance scores. |
| Wrong checkpoint | Trace callback best path, loaded path and checkpoint metadata; do not load an entire GPU checkpoint or run training merely to confirm path selection. |

The actual project's code must be exercised or traced for the finding. A generic counterexample proves the statistical principle, not that the repository contains the bug.

## Do not report these as bugs without additional evidence

- A registered Metric logged through Lightning without manual reset, where the installed integration owns the lifecycle.
- Global fixed-threshold F1 computed from summed confusion counts rather than stored predictions.
- Standard EER/ROC or official minDCF threshold sweeps on test used only to report that descriptive metric.
- Per-utterance normalization performed at inference, with no held-out population fit.
- Speaker overlap allowed by the declared protocol; parameter-only freezing with intentionally adapting BatchNorm.
- Rank-zero-only local metric on already gathered data with synchronization disabled; supported non-padding evaluation samplers.
- A documented last-checkpoint protocol, deliberate fine-tuning from weights, stochastic training or declared test-time augmentation.
- Valid macro-per-group statistics, approximate histogram AUC with disclosed definition, or architecture-specific tuning under a fair stated budget.

## Needs Verification example

`The paper claims unseen generators, but available manifests do not identify which source model produced attack family X. Training excludes the evaluation attack IDs; shared generator ancestry cannot be determined. Obtain the attack-to-generator mapping and compare train, validation-selection and test families. No leakage finding is established.`

Keep such questions few and consequential. A missing control alone is not proof of failure.

## Empty / filtered report example

```text
No high-confidence correctness or scientific-validity issues found in the reviewed scope.
Scope qualifier: P0/P1-only review of the current evaluation diff.

Scientific Validity: NOT REVIEWED — paper claims and selection history not assessed.
Evaluation Integrity: PASS — inspected score/metric path and CPU fixtures.
Data Leakage Risk: NOT REVIEWED — split construction and data not reviewed.
Reproducibility: NOT REVIEWED — resume and run artifacts not reviewed.
Distributed Correctness: NOT REVIEWED — no distributed path in this diff.
Training & Numerical Correctness: NOT REVIEWED — training and precision paths outside scope.

Reviewed scope: specified revision/diff and necessary metric callers; list actual probes.
Not reviewed / remaining uncertainty: full manifests, training, GPU/DDP runtime,
paper-compliance evidence, and issues below the requested severity threshold.
```

Replace every assessment with evidence from the actual review. PASS is scoped; an empty or partial review is not a clean bill of health for the project.

If split logic was substantively inspected but the required source-lineage manifests were unavailable, `Data Leakage Risk: PASS WITH CONCERNS — split logic reviewed; source independence remains unverified` describes partial coverage. If a confirmed training finding violates a claimed frozen-backbone contract, the Training & Numerical Correctness line must reflect that failure or bounded defect; it cannot remain PASS. Neither example justifies claiming the paper's conclusions are invalid without tracing the scientific impact.

For a Chinese no-finding report, use `在本次审查范围内，未发现高置信度的正确性或科学有效性问题。` Keep the assessment labels/status values above in English and write scope, evidence and reasons in Chinese.
