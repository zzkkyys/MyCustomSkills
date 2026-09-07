# Metrics and evaluation integrity

## Reconstruct the estimator

For each selected/reported number, record its evaluation unit (frame, crop, utterance, speaker, trial), score domain, positive class, score direction, subset, weighting, threshold source, reduction, distributed state and output units. Trace dataset/protocol labels → loss targets → logits → exported scores → metric call → logger/table. Names are insufficient evidence.

Check shapes, broadcasting, squeezed singleton batches, class axes, ignored labels, sample weights and multiclass/multilabel semantics. Ensure undefined cases (empty split, single class, zero denominator, absent class, NaN/Inf) are handled according to the protocol and cannot silently yield an excellent-looking zero. Check units: a fraction 0.02 and 2% must not be compared or printed as the same raw number.

## Global statistics versus reducible state

| Quantity | Valid aggregation and common error |
|---|---|
| Mean loss / Accuracy at a fixed decision rule | Sum of actual loss numerators/correct counts divided by the matching sample/token/weight denominator. Batch-size weighting works only when that is the loss's true denominator; unweighted mean of unequal batches is wrong. |
| F1 at a fixed threshold | Aggregate TP/FP/FN (per class where applicable), then compute the specified micro/macro/weighted statistic. Global scores are useful for threshold work but not required when sufficient counts exist. Averaging batch/rank F1 generally changes the estimand. |
| AUC, exact AP, ROC/PR, EER | Aggregate the complete score/label/weight population before ranking/threshold sweeps; scalar batch/rank averages are generally invalid. Valid streaming/distributed implementations may use mergeable sufficient states or documented approximations; inspect the algorithm. |
| Binned AUC/AP or threshold-grid curves | Merge counts at the same predefined thresholds before computation. Approximation is not a bug if consistent with the claimed estimator; check resolution and compare like with like. |
| Per-speaker/per-condition macro results | Compute the protocol's actual groups then average using its specified weights. A batch is not automatically a scientific group. |

Do not assume all threshold-dependent statistics require retaining scores. Fixed-threshold Accuracy/F1 can be computed from counts. Likewise a deliberately defined per-example multilabel F1 can have an additive numerator; distinguish that estimand from dataset-level binary/macro F1.

Review `self.log`/`self.log_dict`: `on_step`, `on_epoch`, `batch_size`, `reduce_fx`, `sync_dist`, `prog_bar`, `logger`. A scalar reduction cannot reconstruct rank-global EER/AUC. `sync_dist=True` is not proof of a global metric. A displayed/logged value must match the value used by callbacks and reporting.

## TorchMetrics state contract

Inspect `update`, `compute`, `reset`, `add_state`, `dist_reduce_fx`, compute-time sync, forward-time sync and caching in the actual version. Determine whether `forward` returns a batch or running quantity for this metric. Separate train/val/test and independent dataloaders/folds; MetricCollection naming or copying must not accidentally share mutable state.

Determine whether Lightning owns compute/reset when logging the Metric object, or user code owns a manually computed scalar. Do not mechanically demand manual reset in framework-managed paths. Verify state clears after sanity validation, each epoch/test invocation and repeated evaluations. Do not update twice, average cumulative snapshots, or reset before consumers compute. Check temporary synchronization/unsynchronization when calling compute repeatedly.

State reductions must fit the estimator: concatenate raw scores/targets, or sum compatible counts. If gathered global predictions are fed to a metric that also synchronizes, check double ingestion, duplicated denominators, excessive memory and rank-divergent collectives. Read [distributed-training.md](distributed-training.md). Starting points, to be resolved to the installed version: [TorchMetrics source](https://github.com/Lightning-AI/torchmetrics), [Lightning integration](https://lightning.ai/docs/torchmetrics/stable/pages/lightning.html).

## EER / AUC / AP

For EER inspect miss and false-alarm definitions, positive class, direction, threshold endpoints, comparison equality (`>` vs `>=`), ties, interpolation or closest crossing, and fraction/percentage conversion. Compare against the benchmark's exact script on identical scores; legitimate EER estimators may differ slightly at finite sample sizes. Never fix reversed scores by automatically taking `min(EER, 1-EER)` or `max(AUC, 1-AUC)`; that can conceal a semantic bug or use test performance to pick orientation.

For AUC inspect whether continuous scores are preserved instead of hard predictions, binary vs multiclass strategy, score columns and label order. A monotonic score transformation preserves binary ranking in exact arithmetic; logits are not inherently wrong. But `logit_1` alone is not generally equivalent to the two-class softmax probability: the ranking depends on the margin `logit_1 - logit_0`. Clipping, saturation and low precision can add ties. AP and trapezoidal area under a PR curve are different estimators; check what the paper claims.

Computing test EER, ROC/AUC, or protocol-defined minDCF by scanning test scores is a descriptive metric calculation, not automatically test leakage. Reusing the selected test threshold as a fitted deployment rule, reporting optimized test F1 as held-out operating performance, or using these metrics to select a model is a different operation. Fixed-threshold F1/Accuracy and actual DCF require threshold provenance. An explicitly declared oracle upper bound is valid only as that bound.

## a-DCF / t-DCF

Identify benchmark year, track, cost/prior configuration, score orientation, trial classes and exact evaluator revision. Do not substitute binary EER, generic minDCF or t-DCF for a-DCF because names sound similar.

- a-DCF: trace target, nontarget and spoof trials for the system being evaluated, corresponding miss/false-accept terms, priors/costs and normalization. Verify the published protocol's classes and combined-system scores exist; a binary CM-only score/label vector may be insufficient.
- t-DCF: trace CM and ASV roles, target/nontarget/spoof ASV scores or protocol-supplied ASV error rates, fixed ASV operating point and CM sweep. Coefficients, normalizer and constraints depend on evaluator variant. Verify these inputs rather than guessing a formula from memory.
- Distinguish minimum versus actual cost at a predetermined threshold, normalized versus unnormalized cost, and pooled versus condition-specific scoring. Validate file/trial joins, missing/duplicate IDs, score order and condition filters before blaming metric arithmetic.
- Use the locally bundled official scorer as primary comparison after checking provenance/version; do not silently replace it with another year's script. For ASVspoof 5, the [official evaluation package](https://github.com/asvspoof-challenge/asvspoof5/tree/main/evaluation-package) documents track-specific inputs and metrics; it is not a universal protocol for all years.

## Active verification

Use tiny fixed score/label arrays to test perfect separation, reversed direction, ties, severe imbalance, uneven batches, empty/single-class input and repeated compute/reset. Independently calculate expected pairwise AUC or confusion counts rather than comparing two wrappers around the same implementation. Compare official scorer outputs where applicable.

For deterministic fixed utterance-level scores, permuting order, changing batch size, and partitioning among ranks should preserve the defined global metric within numerical tolerance after intended sample accounting. A legitimate stochastic crop/TTA policy must first be fixed or recorded for this comparison. Check sorted ID/score/label records and unique trial counts as well as the scalar: some duplicated populations leave AUC/EER unchanged.

Record the executed command, input construction and observed result for decisive probes. A metric-only test does not establish the absence of real dataset leakage or prove multi-GPU runtime behavior.
