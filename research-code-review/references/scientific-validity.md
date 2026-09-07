# Scientific validity and experiment/specification compliance

## Claim-to-implementation evidence

Use README, paper draft/method, experiment documentation, config comments and official protocol to identify what is claimed. Build an internal mapping: claim → relevant data population/constraint → code/config/artifact evidence → agreement or contradiction. Missing prose is a limitation; contradictory prose requires identifying which specification governed the run, not choosing whichever makes a finding easier.

Review both implementation correctness and compliance. A correct utterance-random split does not implement a claimed speaker-independent split. A technically unseen training generator may still have influenced validation selection and thus contradict a stronger unseen-generator claim. Quote the decisive claim briefly and cite its location alongside the implementation.

## Held-out independence

Trace test-derived information into checkpoint selection, epochs, architecture, hyperparameters, early stopping, preprocessing/augmentation choice, threshold/calibration and score-fusion weights. Inspect optimizer/callback monitor inputs, sweep objectives, scripts that parse test reports, notebook cells and reporting selection. Demonstrated test-controlled selection is P0/P1 according to the reach of the invalidated claim.

Running a test loader during training establishes access, not automatically selection. Find the feedback path or documented repeated choices. Names like `test_eer` or comments alone may be misleading; inspect the actual dataset and consumer. Do not infer human test-driven tuning solely from code availability or accuse the author of misconduct.

Distinguish valid descriptive threshold sweeps (EER, AUC, protocol minDCF), clearly labeled oracle upper bounds and declared transductive adaptation from operational thresholds/model choices fitted on test. Read [metrics-evaluation.md](metrics-evaluation.md). An exception must match the stated protocol and comparisons, not be invented to excuse an accidental leak.

## Ablation and baseline fairness

Compare actual resolved configs and entrypoints, not just config filenames. Check data/splits, pretrained data/checkpoints, feature extraction, augmentation, selection/evaluation protocol, metric implementation, seeds, per-device/effective batch, optimizer/scheduler, total updates/seen samples, epochs, precision, crop/TTA/fusion and training/search budgets.

If the paper claims only one module changes, identify other operative differences (e.g. 32 vs 64 batch, 100 vs 200 epochs) and explain their effect on that attribution. Equal epochs may imply different compute or optimizer updates; equal FLOPs or equal updates may be a legitimate alternative budget. Do not automatically demand identical hyperparameters across architectures: architecture-appropriate tuning can be fair under a disclosed comparable selection/search budget.

Check baselines are not unintentionally degraded by wrong preprocessing, weights, label conventions or shorter selection budgets. Conversely, external-data/pretraining advantages can invalidate an isolation claim while remaining legitimate for a disclosed system comparison. Report concrete confounds against the stated comparison, not general methodological preferences.

## Sampling unit and reporting

Trace final table/plot code back to unique runs, checkpoints, trial scores and evaluator outputs. Check pooling versus per-condition macro averaging, confidence interval unit, missing/failed-run filtering, stale cached results, percent scaling and accidental best-over-test-seeds selection. Do not treat every macro/weighted choice as wrong; compare the implemented estimand to the protocol.

For significance/bootstrap claims, assess independence: many crops of one utterance or utterances from a shared source can be dependent. Sample/resample at the unit justified by the claim, and preserve pairing for paired comparisons. Flag a mismatched procedure only when the project actually makes a conclusion that relies on it; do not require statistical machinery for every codebase.

Check cross-validation independence and whether model/threshold choices are made inside the appropriate development folds. An outer test fold reused for selection cannot serve as untouched performance evidence. All-data final training can be legitimate after cross-validation, but its training score is not a replacement for out-of-fold evaluation.

## Conclusions and limits

Explain which experiment/metric/claim becomes unreliable, and why, without inventing the magnitude or claiming all results are inflated. Some bugs depress performance or change rankings unpredictably. A static review cannot prove generalization, causal claims or unseen manual tuning history. Explicitly distinguish code-supported findings from scientific questions needing data or additional experiments.
