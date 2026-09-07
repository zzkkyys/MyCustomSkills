# Reproducibility and experiment identity

## Define the claimed repeatability

Distinguish bitwise replay, statistically repeatable training, inference reproducibility and auditable provenance. Do not demand deterministic kernels for every experiment or call normal stochastic variation a bug. Tie missing controls to an actual claim, inconsistent experiment behavior or inability to reconstruct an important reported run.

Trace Python `random`, NumPy (including independently created Generators), torch CPU/CUDA, `seed_everything`, DataLoader generators/workers, distributed process seeds and augmentation-library RNGs. Check when seeds are set relative to split/model/loader initialization. Persistent workers keep state across epochs; a seed in the parent alone may not implement the intended worker policy. Inspect the installed framework's worker handling before requiring custom initialization.

Check identical augmentation streams accidentally repeated across ranks/workers, inadvertent re-seeding every batch, and rank-dependent split generation. A DistributedSampler's reshuffle seed and the data augmentation RNG solve different problems. Hash/set iteration order and random filesystem ordering matter only if they change sample membership, initialization or reporting.

## Artifact provenance

Trace whether a result can be associated with the actual resolved model/data config, dataset/protocol/split version or manifest fingerprint, optimizer/scheduler, seed, per-device batch size, accumulation, precision, devices/nodes, checkpoint, augmentation and preprocessing/calibration state. Include code commit plus relevant dirty changes, package/runtime/CUDA/cuDNN versions and environment where necessary for the claim.

Config defaults are not the final config: follow CLI, environment and config-composition overrides. Inspect run-directory naming, reuse, resume paths, logger IDs and saved score files for collisions and stale-result reuse. A result table should trace back to the corresponding checkpoint, scores and evaluator revision. Missing a particular metadata field alone is not a finding unless it materially prevents reproducing or identifying the experiment.

## Resume versus warm start

Trace entrypoint and checkpoint payload/consumer for optimizer state, scheduler position, epoch, global_step, precision/scaler state where applicable, callback state (including best score and early-stop patience), and data/RNG state required by the claimed replay level. A model `state_dict` or `load_from_checkpoint` alone does not prove full training resume; inspect the subsequent Trainer call.

Check scheduler construction/load ordering, parameter-group consistency, changed batch/world size, accumulation, dataset cardinality and effective LR budget. An intentional weights-only fine-tune is valid if described as such. If the user claims exact mid-epoch continuation, investigate sampler position, worker/prefetch state, augmentation RNG, dropout/CUDA RNG and in-flight accumulation; a framework checkpoint need not capture all of them. Do not assert that Lightning automatically restores arbitrary RNG/worker state.

A small safe comparison can run N uninterrupted updates versus K updates + save/load + N−K updates in an isolated fixture, comparing update count, LR schedule, optimizer state and appropriate model/output tolerances. Match the tested precision/device/loader to the claim or state the gap. Do not resume into live experiment directories to validate restoration.

## Multi-run conclusions

Check scripted seed sweeps actually vary the seed and do not reload identical completed runs or overwrite each other. Distinguish mean±standard deviation, standard error and confidence interval; trace the number of independent runs. Selecting the best seed and presenting it as the average is an evidenced reporting defect. Lack of several seeds alone is not a coding bug; use [scientific-validity.md](scientific-validity.md) when uncertainty is central to a claim.

Official version-sensitive starting point: [PyTorch reproducibility notes](https://docs.pytorch.org/docs/stable/notes/randomness.html). Use the actual run's version and hardware for conclusions.
