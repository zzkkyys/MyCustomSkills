# DDP and multi-GPU correctness

## Establish the actual execution

Read devices, nodes, accelerator, strategy/DDPStrategy, world size, sampler construction/replacement, iterable/map-style dataset, batch sampler, dataset length, precision and gradient accumulation. Verify Lightning's installed sampler policy and any custom overrides. `global_rank` identifies a process globally; `local_rank` repeats across nodes and cannot alone protect a shared output.

## Sample population

Trace each split's sharding across both ranks and DataLoader workers. For the standard PyTorch DistributedSampler, inspect padding/dropping and the resulting sample indices at the configured dataset length and world size. Custom samplers/Lightning behavior require their own evidence. Distributed training padding can be an accepted sampling design; evaluation padding or dropping changes the measured population unless handled consistently with the protocol.

Check `drop_last` at both sampler and loader levels. On a tiny non-divisible population, compare expected IDs against all emitted IDs; count omitted and extra occurrences. Shuffle alone is not a bug if score/label/ID alignment is maintained. `set_epoch` ownership matters for training reshuffling; inspect whether the framework calls it before requiring manual calls. Iterable datasets may need rank AND worker sharding to avoid repeated streams.

Do not remove every duplicate by filename. Repeated crops, legitimate ASV trials for one utterance and sampler-added padding have different meanings. Preserve a stable sample/trial ID and occurrence/mask where needed. If padding must be excluded, identify its origin before reducing sufficient statistics; counts cannot subsequently recover per-sample duplication information.

## Global estimator

Trace the data represented by every `all_gather`, `all_reduce`, `sync_dist`, Metric state and logged scalar. Use [metrics-evaluation.md](metrics-evaluation.md) for estimator-specific rules. Rank EER/AUC/F1 scalar averages generally cannot replace global computation; F1 can instead sum compatible TP/FP/FN counts.

Check sum versus mean and denominators before diagnosing double reduction. Framework mean reduction followed by a second `/ world_size` may be wrong; sum followed by one division can be correct. Identically replicated scalars reduced by mean are not numerically wrong merely because work is redundant. Verify uneven local sample/weight counts and empty ranks.

For raw score gather, verify backend/API support for uneven shapes. A safe implementation may gather lengths, pad, gather and mask valid elements, use supported variable-size collectives, or write rank shards. Do not assume a generic `all_gather` accepts arbitrary shapes. Gather `(trial_id, score, label, weight)` consistently, preserving leading rank dimensions and flatten order. Never zip rank-major scores with an unrelated original-order ID list.

## Collective participation and deadlocks

All participating ranks must enter compatible collectives in the same order. Watch rank-zero guards around synchronized `Metric.compute()`, `self.log(sync_dist=True)`, all-gather or callbacks that perform hidden synchronization. Rank-zero output is appropriate after required collectives; rank-zero-only compute is appropriate only if it is purely local on already gathered data and does not secretly synchronize.

Unequal batch counts and data-dependent branch/skip logic can hang backward or validation collectives. Check empty datasets, uneven inputs, manual optimization, conditional parameter usage, unused-parameter options and static-graph assumptions against the actual model. A custom training gather may need autograd-preserving communication; evaluation gather normally should not retain graphs. Do not treat every detached gather as a training bug without tracing its role in the loss.

Inspect loss normalization with DDP gradient averaging and accumulation: averaging rank means on unequal local denominators differs from the intended sample/token-weighted global objective. Confirm per-process batch size and world-size changes match the claimed effective batch and update budget.

## Outputs and state

Inspect shared directory creation, prediction CSV/JSON, figures, checkpoints, logs and W&B artifacts for write collisions. Accept `trainer.is_global_zero`, equivalent global-rank protection, unique per-rank shards with a validated merge, or framework-managed rank safety. Directory `exist_ok=True` alone does not protect concurrent file writes. Barriers and atomic writes must follow a coherent lifecycle; do not sprinkle barriers as a generic fix.

Check final completeness: exactly the intended IDs/trials, correct score-label association, deterministic merge policy, and no hidden rank-local metric in the final report. See [reproducibility.md](reproducibility.md) for resume and output provenance.

## Verification scope

First simulate partitioning/padding and merging on CPU with a tiny non-divisible dataset. Compare one-partition and multi-partition ID sets, records and metrics. This tests aggregation logic, not NCCL or Lightning runtime. If an existing small CPU multi-process test is safe, bound its runtime to avoid hangs. Real GPU/DDP/precision behavior remains unverified without appropriate authorized hardware checks.

Version-specific lookup: [PyTorch distributed documentation](https://docs.pytorch.org/docs/stable/distributed.html), [data loading and DistributedSampler](https://docs.pytorch.org/docs/stable/data.html). Use the project's version/source before applying mutable stable defaults.
