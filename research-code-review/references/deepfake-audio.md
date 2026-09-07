# Audio, speech and deepfake detection

## Labels, scores and units

Never assume `bonafide=0` or `spoof=1`. Trace protocol string → dataset integer → CE class index or sigmoid/BCE target → model output → score export → metric positive label. Record whether higher score means bonafide, spoof, target acceptance or something else. Check `softmax(logits)[:, 0/1]`, sigmoid, logit margins and negation against that contract.

Verify numeric class ordering is stable across splits/configs and independently constructed label encoders. A label-1-spoof AUC computed with P(bonafide) reverses ranking unless the evaluator explicitly adjusts orientation. The scalar's name is not evidence of that adjustment. Ensure protocol-ID/score joins survive DDP gathering, sorting and segmentation.

Use [metrics-evaluation.md](metrics-evaluation.md) for whole-population EER/AUC/F1, threshold provenance and a-DCF/t-DCF. Score direction is semantic; never choose its sign based on which gives a better test score.

## ASVspoof protocol

Identify year, task/track (e.g. the applicable LA/PA/DF or newer track), release, train/dev/eval subset and official scoring revision. Do not guess speaker/file/attack/label column positions from another year's protocol. Inspect actual rows, headers, parsers and supplied documentation. For ASV trial protocols, distinguish target/nontarget/spoof classes and trial keys from binary CM labels and utterance IDs.

Validate whitespace/header handling, placeholder values, extension/path construction, duplicate rows, condition filtering, unknown labels and count preservation. Ensure score files contain precisely the intended IDs/trials and expected column order. Compare locally bundled official scoring/protocol files first after checking they match the benchmark. [ASVspoof 2021](https://github.com/asvspoof-challenge/2021) and [ASVspoof 5](https://github.com/asvspoof-challenge/asvspoof5) are official lookup starting points; neither defines every ASVspoof edition.

Check pooled versus condition-specific results, hidden keys, excluded trials and any required ASV scores/costs for tandem/system metrics. Do not run a scorer merely because it has the right filename; inspect side effects and inputs first. Unknown/unavailable evaluation keys limit verification and must not be reconstructed by guessing labels.

## Cross-dataset / unseen attack

For train A → test B, trace B's involvement in normalization, feature selection, checkpoint/architecture tuning, calibration, threshold and fusion, including validation sets and pretraining/fine-tuning data. A train-loader exclusion alone does not establish an unseen-attack or unseen-generator claim. Interpret “unknown” relative to the paper's exact claim; different generator names can denote the same underlying model family or source pipeline, requiring metadata evidence.

Trace source utterance, source/target speaker, generator/source pairing and derivative fake variants through splits. Speaker overlap may be allowed; show why the actual overlap defeats the claimed generalization before reporting. Read [data-leakage.md](data-leakage.md) for source grouping and bounded verification.

## Acoustic preprocessing parity

Compare training, validation, test and standalone inference on these concrete transformations:

- File decoding, actual sampling rate versus assumed rate, resampling execution (changing metadata is not resampling), channel axis and mono/stereo handling, waveform amplitude scale and clipping.
- Duration in samples/seconds, minimum length, random/fixed/repeated cropping, padding mode and length masks, silence trimming and normalization order. Confirm padding does not enter pooling/statistics unintentionally.
- STFT/FFT window and hop, `center`/padding convention, magnitude versus power, mel/LFCC/CQT parameters, frequency bounds, log base/floor, deltas, spectral normalization and cache provenance.
- Multi-crop/frame-to-utterance aggregation, score-domain choice and output ID alignment; a variable number of crops must not silently turn utterance-level evaluation into length-weighted frame evaluation.

Differences can be intentional augmentation or evaluation design. Tie a finding to the trained input contract or stated protocol. Check short, silent, constant and multichannel clips with small fixtures; use [training-inference.md](training-inference.md) for mixed-precision FFT and numerical risks.

## Dataset shortcuts

Inspect whether length, padding, silence, codec/format, sample rate, channel, headers/path metadata or recording condition is label-correlated through construction/preprocessing. Feeding attack IDs or label-bearing filenames to a predictor can be a direct shortcut. A theoretical possibility that a model learns codec cues is not a finding without data/code evidence.

When evidenced, explain whether the shortcut invalidates claimed acoustic forgery detection, cross-condition generalization or an ablation interpretation. Intentional metadata baselines or within-condition tasks are not automatically invalid. Do not manufacture a performance-inflation claim without an observed confound or reachable unintended feature.
