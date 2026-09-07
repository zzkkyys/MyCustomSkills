# Data lineage, splits and fitted preprocessing

## Trace actual membership

Follow raw data → protocol/manifest → split → preprocessing/augmentation → normalization/cache → dataset → dataloader. Locate effective paths after config/CLI/environment overrides, fallback folders, globbing, subset filtering, split aliases and DataModule stages. Check parsers against representative real rows and the corresponding official protocol schema. A variable named `val` can hold test data.

Validate joins and counts: canonical IDs, duplicates, missing files, unexpected labels/attacks, accidental inner-join exclusions and broad exception handlers that silently skip failures. `zip` truncation and positional alignment across independently sorted files can corrupt labels. Hash or inspect only a bounded relevant sample when full datasets are large; do not claim a full overlap audit from a sample.

## Independence follows the scientific unit

Check exact copies and underlying lineage, not just filenames. Where available trace source utterance, speaker, target speaker, original video/source identity, generator/attack, session and recording condition. A source A generating fake A1 and A2 may cross splits under different filenames. Augmented/cropped/encoded copies should follow the grouping required by the claim; splitting after generating variants can leak the same content.

Use manifests, source IDs, stable content hashes or documented grouping metadata to demonstrate overlap. Renaming or transcoding can defeat byte hashes; absence of a hash match does not prove source independence. Missing source metadata is a bounded uncertainty, not evidence that leakage exists.

Tie overlap to the intended generalization: speaker-independent evaluation requires the specified speaker groups to be disjoint; an in-speaker protocol may intentionally share speakers. Known-generator detection can share generators; an unseen-generator claim requires checking training AND validation selection, normalization, calibration and tuning. Session/recording correlations can be confounders without automatically being direct train/test contamination. Use [scientific-validity.md](scientific-validity.md) to assess the claim.

## Fitted state provenance

For mean/std, scaler, normalizer, PCA, global CMVN, feature selection, vocabulary/codebook where relevant, calibration, threshold and fusion weights, identify `.fit`/estimation inputs, stored artifacts and consumers. Distinguish train-only, development/validation, train+validation and test populations.

Fitting on test and feeding that state into training or a held-out decision pipeline violates ordinary held-out evaluation. An explicitly declared transductive/test-time-adaptation protocol needs a separate assessment: check what labels/information are permitted, model-reset policy across samples and comparator fairness. Do not silently accept such a protocol for a claimed inductive result.

Per-utterance normalization computed from the utterance at inference is not inherently test leakage. Fixed signal transforms also need not be fitted. Distinguish these from population statistics estimated across the held-out set. Train+validation refitting after all choices are frozen may be permitted for a final test, but the reused validation population can no longer serve as independent selection evidence.

Check cross-validation: fit transformations separately inside each training fold; hyperparameter search and reporting must respect outer/inner roles. Precomputed features and cached normalization can bypass otherwise correct split code. Cache keys should distinguish data version, transform parameters and any fitted split-specific state when those change outputs.

## Augmentation and preprocessing

Determine where stochastic augmentation, random crops, resampling, feature extraction, silence handling, normalization and padding execute. Validation/test augmentation is a defect only when it violates the protocol or makes the reported estimator/selection unintentionally stochastic; declared TTA and multi-crop evaluation are valid if aggregated and reported correctly.

Check train/val/test parity for intended invariants and document legitimate differences. Augmentation libraries or transform objects shared by reference can mutate evaluation behavior when train config changes. Persisted caches must not silently serve features generated for another split/config. See [deepfake-audio.md](deepfake-audio.md) for acoustic details.

## Decisive checks

Compare split ID sets and required group/source sets; inspect counts before/after joins; trace fitted artifact provenance; inspect the actual rows implicated by a suspected leak. A finding needs reachable code or data evidence and the violated experimental claim. State whether you inspected only split-construction logic, sampled manifests, or complete available manifests; data not present cannot be certified leak-free.
