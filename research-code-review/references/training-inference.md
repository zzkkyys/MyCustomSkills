# Training, inference, precision and experiment stability

## Loss and gradient path

Trace input/target shape and meaning through model, loss and optimizer. Check cross-entropy class indices, BCEWithLogits versus probability losses, class weights, soft targets, mask/ignore-index semantics, time/channel/class dimensions, reduction denominator and loss mixing coefficients. Do not infer misuse from a loss name: inspect custom wrappers. Unintentional broadcasting can silently turn a per-example loss into pairwise comparisons.

Follow `requires_grad`, `.detach`, `.data`, `no_grad`, inference mode and tensor reconstruction around trainable features/losses. Verify intended parameters receive finite gradients and belong to an optimizer; check dynamically created/unregistered modules, newly unfrozen parameters absent from groups, accidental duplicate groups and optimizer construction before module replacement. Do not flag deliberately detached teacher/target branches.

If the backbone is claimed frozen, check parameter updates AND BatchNorm running statistics and Dropout behavior. Calling `.train()` on the parent can reactivate child behavior after a one-time `.eval()`. Parameter freezing does not require frozen running statistics in every valid design; establish what the author intends and how it affects the result. Confirm independent inference sets the intended eval behavior; `no_grad()` alone does not do that.

For accumulation, calculate the intended effective sample/token denominator and optimizer-update count. `per-rank batch × ranks × accumulation` is only the nominal sample count for equal complete batches; masks, partial windows and varying lengths can change weighting. Check LR schedules, clipping, zeroing and skipped updates against that count. Use the Lightning and distributed references for ownership and gradient reduction.

## Precision and CUDA

Identify `32`, `16-mixed`, `bf16-mixed`, true-half modes, custom autocast, GradScaler, manual `.half()` and the Lightning precision plugin. Trace actual dtypes of parameters, buffers, input features, loss intermediates and metric states. Nested autocast can be intentional, including a local float32 stability region; report only a demonstrated mismatch or bypass. BF16 and FP16 have different range/precision properties; do not demand a GradScaler for BF16 by rote.

Inspect log/exp, softmax/log_softmax, divisions, normalization, cosine/distance, variance/std, FFT/STFT and spectral features for input domain/range, zero norms, silent audio, log(0), overflow/underflow, NaN/Inf and unsupported dtype/device/shape combinations. Check whether epsilon placement and masks preserve the intended quantity; adding epsilon everywhere can change an estimator. Prefer stable primitives and selective higher precision when the actual operation needs them.

Examine operations under realistic silence, short/constant clips and extreme but plausible logits. Compare a tiny float32 reference where supported. An FP16 CPU failure does not establish a CUDA autocast bug; unavailable target hardware is uncertainty. CUDA kernels, FFT restrictions, deterministic modes, TF32 and precision behavior require version/hardware evidence. Starting point: [PyTorch AMP documentation](https://docs.pytorch.org/docs/stable/amp.html).

## Independent inference contract

Review `trainer.test`, `trainer.predict` and custom inference scripts separately from training. Trace checkpoint selection/loading, architecture/hyperparameters, all learned preprocessing state, label mapping, score direction, device, precision, batching, crop/frame aggregation and output ordering. Inspect model wrappers/compiled modules and partial state-dict loading where relevant.

Verify the deployed feature is the trained feature: frontend type, sample rate, normalization, tensor axes, lengths/masks and pooling. Explicitly compare representative train-eval and standalone-infer paths for one fixed input/checkpoint. Different frontends or normalization artifacts can change the claimed system even when weights load successfully.

At the reporting unit, ensure frame/crop scores form the intended utterance/trial score before metric computation; check aggregation in probability versus logit space, missing frames, padding masks and number-of-crops weighting. Match outputs to stable IDs after sorting, bucketing, shuffling or gather. Do not accept identical aggregate metrics as proof of correct ID alignment.

## Material memory and performance

Investigate resource issues only with a reachable accumulation/synchronization path and realistic workload consequences. Lists of GPU losses/embeddings with graphs, missing detach in retained outputs, stale epoch buffers and storing full-epoch tensors on every rank can grow memory until OOM. Detached tensors can still occupy GPU memory; exact rank metrics may legitimately need O(N) scores but need not retain O(N) model graphs.

Check repeated evaluation accumulation, unnecessary feature recomputation/copies, frequent GPU→CPU synchronization (`.item()` in hot loops), blocking data loading, worker memory multiplication and length-dependent batch OOM. Assess `num_workers`, `pin_memory`, `persistent_workers` and prefetch against the actual device, platform, memory and data shape; no setting is universally required.

Quantify bytes/steps or use existing timing evidence when possible. One logging `.item()` is not a finding by itself. Report only credible OOM, severe slowdown, validation growth, output corruption or long-run interruption. Do not run a benchmark or training job of substantial cost without authorization.
