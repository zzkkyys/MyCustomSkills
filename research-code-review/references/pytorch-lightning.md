# PyTorch / Lightning lifecycle

## Establish the running version

Inspect `pyproject.toml`, requirements, lock files, environment/container definitions and recorded run metadata. In the project's existing interpreter, `importlib.metadata.version()` can inspect `torch`, `lightning`, `pytorch-lightning`, `torchmetrics`, and `torchaudio` without importing the training entrypoint. Both Lightning distributions can coexist: trace whether the code imports `lightning.pytorch` or `pytorch_lightning` and whether components mix namespaces.

Check the matching installed implementation, including subclass overrides, before asserting behavior for hooks, sampler injection, logging/reduction, optimization, checkpoint restoration or precision. Prefer version-tagged official source/docs when local evidence is incomplete. Do not infer runtime version from an unbounded requirement or silently upgrade the environment. Mutable documentation entrypoints: [Lightning documentation](https://lightning.ai/docs/pytorch/stable/), [Lightning source](https://github.com/Lightning-AI/pytorch-lightning). Resolve the project version before using them as evidence.

## Module and hook trace

Trace `forward`, `training_step`, `validation_step`, `test_step`, `predict_step`, `configure_optimizers`, and relevant setup/start/end/batch/epoch hooks. Check batch unpacking, shapes, target encoding, loss reduction, score extraction and returns against their actual consumers. `forward` need not return a loss; different steps can deliberately use different outputs. Use [training-inference.md](training-inference.md) for gradient, numerical and inference checks.

Check that train/val/test transformations and state updates match their roles. Watch mutable globals, counters, shared prediction lists, multiple validation dataloaders and state surviving sanity validation into the real epoch. Establish hook ordering before blaming missing/reset state or a callback reading a value. Verify metric availability at actual checkpoint/early-stop/scheduler decision time, especially step-based validation and intermittent validation. Do not impose removed hooks on modern versions or assume older hooks still execute.

Review DataModule `prepare_data`, `setup(stage)`, and train/val/test/predict dataloaders. Establish which ranks run which methods in this version/config. Per-process state needed by datasets cannot depend on initialization that only one process performs. Ensure `setup('fit')`, `setup('validate')`, `setup('test')` and `setup('predict')` create the intended splits when invoked independently. Check idempotence across repeated setup and validation; setup must not silently redraw splits or overwrite fitted transforms. See [data-leakage.md](data-leakage.md).

## Optimization ownership

Determine `automatic_optimization` and enumerate who zeros gradients, performs backward, steps each optimizer, clips gradients and advances each scheduler. In automatic mode, inspect manual calls for actual duplicate/missing operations; do not require redundant boilerplate that the framework owns.

For manual optimization trace a full accumulation window, including its final partial window:

- Match `manual_backward`, loss scaling, backward count, zeroing, optimizer stepping and intended gradient accumulation. Trainer accumulation settings must not be assumed to implement the manual loop.
- Verify each optimizer's parameter ownership, toggle/untoggle or equivalent isolation, overlapping groups, frozen parameters and conditional update paths. Check graph reuse only where multiple backwards require it.
- Confirm optimizer wrappers and precision plugin integration for AMP/scaling. Raw optimizer calls may bypass framework behavior; trace the installed implementation before reporting.
- Verify clipping occurs at the correct stage with appropriately unscaled gradients; ensure scheduler timing and monitored values follow actual optimizer updates. Do not assume a manual loop inherits automatic scheduler `interval`/`frequency` handling.

For `configure_optimizers`, check the returned structure, parameter groups, LR/weight decay, scheduler `interval`, `frequency`, `monitor` and optional strictness against the installed contract. For ReduceLROnPlateau, trace the real monitored metric, its direction, freshness and cadence. Check step vs epoch schedules against accumulation and actual optimizer updates, including resume and changes in device count. Multiple optimizers' support differs by Lightning version.

Official lookup for ownership details: [manual optimization guide source](https://github.com/Lightning-AI/pytorch-lightning/blob/master/docs/source-pytorch/model/manual_optimization.rst). Select the matching release tag before using this mutable branch to establish runtime behavior.

## Logging and state

Read [metrics-evaluation.md](metrics-evaluation.md) whenever `self.log`/`self.log_dict` or TorchMetrics affects evaluation. Inspect `on_step`, `on_epoch`, `prog_bar`, `logger`, `sync_dist`, `batch_size`, `reduce_fx`, and any dataloader index/name suffix. These options control transport/display/reduction; they do not define a scientifically valid estimator.

Trace the logged object: a per-batch scalar, a globally computed scalar, or a registered stateful Metric object have different lifecycles. A running `compute()` scalar logged each batch and then averaged is not the final epoch metric. Resolve reset/synchronization ownership and callback keys, including step/epoch suffixes, in the actual version. Avoid double updates through both `metric(...)` and `metric.update(...)`.

## Selection and actual checkpoint use

Inspect ModelCheckpoint and EarlyStopping `monitor`, `mode`, `save_top_k`, `save_last`, filename, `every_n_epochs`, `every_n_train_steps`, and validation/save timing. Derive direction from the metric implementation: EER/error/cost usually minimize; AUC/Accuracy/F1 usually maximize. Missing or stale monitored values may fail late or select the wrong epoch. No-best-checkpoint configurations may be intentional; judge them against the claimed selection protocol.

Follow saved checkpoint paths into `trainer.test`, `trainer.predict`, `load_from_checkpoint`, explicit `torch.load` consumers, and independent scripts. Distinguish `best`, `last`, explicit file and current in-memory weights. Resolve defaults from version/call context; never assume `ckpt_path=None` means best. Check callback identity when multiple checkpoint callbacks exist, existence of a selected checkpoint before testing, and whether architecture/config changes make weights partially load (`strict=False` must not hide missing learned components).

Trace monitor provenance: validation names can conceal a test loader. Test-controlled selection can invalidate held-out results even with otherwise correct callbacks. Verify output filenames/directories avoid collisions across experiments and resumes without creating/deleting them during review.
