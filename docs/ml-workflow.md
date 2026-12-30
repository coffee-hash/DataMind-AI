# Training, evaluation and prediction

## Phase 9 boundary

The [preprocessing engine](preprocessing.md) provides versioned recipes and a fold-specific fit and transform interface. Prediction previews exercise the split and transformation path. [AutoML Studio](automl.md) implements classical model comparisons, split manifests, persistence and winner evaluation. [Phase 9 evaluation](evaluation.md) adds fold replay, diagnostics, hyperparameter search and selection. The broader contract below describes the intended lifecycle including future capabilities.

## Common contract

1. Authorize project and immutable version. Select supervised classification or regression explicitly. Show inferred column types for confirmation. Require distinct features, exclude target, internal IDs, post-outcome fields and user exclusions. Review proxies, duplicate groups, time and missing labels. Fail if insufficient observations or class support. Warn when prior full-data exploration informed feature choices.
2. Inspect lineage. Replay deterministic row-local casts and renames. Treat global imputation, scaling, category discovery, outlier thresholds and feature selection as training recipes. Rebuild from pre-fit data or refuse training if reconstruction is impossible. Keep duplicates and entities in one partition.
3. Freeze train and untouched test row IDs with a seed before any fitting. Use stratified classification, random regression, grouped folds for entities or forward-only time splits with a gap. Reuse membership across candidates. Fit only inside each training fold. Hold back a validation subset within training if folds are impractical.
4. Compare a dummy baseline with candidate validation scores on the same rows. Classification offers macro F1, balanced accuracy, confusion matrix and ROC AUC when defined. Regression offers MAE, RMSE and R² when defined. Record objective direction, dispersion, sample counts, timing and undefined metrics as null with reasons. Select by validation only.
5. On explicit finalization refit the chosen configuration on development rows, evaluate test once, mark the split consumed transactionally and save the full inference bundle. Subsequent tuning needs an independent holdout for an unbiased claim. Record artifact digest, schema, feature order, label map, package versions and seed. Never expose holdout scores in trial selection.

## Classical engine

Build scikit-learn ColumnTransformer pipelines with numeric imputation and optional scaling, categorical imputation and unknown-safe one-hot encoding. Cap cardinality and matrix size. Start with logistic regression or ridge and random forests. Add XGBoost for bounded boosting. Use imbalanced-learn within training folds only, choosing compatible sampling or class weights. Optuna receives validation scores and fixed search spaces with trial and time caps. Keep early stopping data separate from the scoring fold. Save a verified locally generated pipeline. Never deserialize user uploads.

## Neural engine

Reuse the same split and preprocessing rules. Fit vocabularies on training rows with an unknown bucket. Limit dense tensor memory. Use CPU PyTorch Dataset and seeded DataLoader, shuffling training batches only. Start with a configurable small tabular MLP with ReLU, dropout and linear output. Use one logit with BCEWithLogitsLoss for binary, class logits with cross entropy for multiclass, or scalar MSE for regression. Train with AdamW, bounded epochs and gradient clipping. Report validation loss per epoch under eval and no_grad. Stop on patience, restore best weights and record best epoch for final refit. Save state_dict, architecture parameters and preprocessing separately. Load with weights_only and a fixed architecture registry. Reject NaN losses and clean checkpoints on cancellation.

## Inference and interpretation

Validate required fields by name, units and type against the model signature. Reject unexpected columns and incompatible versions. Reorder safely, apply frozen transforms, return decoded labels with probabilities where available or numeric estimates. Never call fit. Record batch row alignment and failure counts. Use SHAP for supported models with a training-only background sample and bounded explanation size. Aggregate encoded contributions back to source features. Show baseline, output scale, signed local contributions and global mean absolute contributions. Label approximations, unsupported architectures and non-causal associations. Reports snapshot these caveats alongside validation and final metrics.
