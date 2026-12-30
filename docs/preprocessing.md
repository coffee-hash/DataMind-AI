# Preprocessing and feature engineering

Open **Dataset Hub → Preview → Preprocess**, or follow **Preprocess** on a quality report. The selected version is the input. Existing uploads, samples and synthetic versions work without re-importing.

## Use the workspace

1. Choose **Exploratory cleaning** for a downloadable derivative. Optionally protect a target. Choose **Predictive pipeline** to prepare features for classification or regression. Select the target and any time or group key before suggesting steps. Switching modes starts a fresh draft.
2. Choose **Auto configure** for editable suggestions. Missing numeric values use medians, remaining gaps use modes and empty columns are removed. In exploration, IQR clipping suggestions start disabled. Verify extremes before enabling them. Predictive suggestions use only training rows and can add date extraction, one-hot or frequency encoding, scaling and balanced weights for a largest-to-smallest class ratio of at least four.
3. Use **Add manually** to choose an operation, then expand its column list. Empty selections adapt to the compatible columns at that point. Explicit selections use exact names. Preview to discover generated names for later steps. Remove columns requires an explicit selection. Use arrows to reorder steps, uncheck to disable, or remove a step. Undo and redo cover the last 50 draft edits in this page. A new edit clears redo. Save before changing versions or leaving the page.
4. **Preview changes** computes the pipeline on the full working partition. Compare row, column and null counts and the first eight rows on each side. Labels are truncated at 120 characters for display. Row removal or sampling can change which records appear.
5. **Save pipeline** validates the recipe again and stores an immutable revision with its source digest. Project history lists the newest 20 at a time. Load a revision on another compatible version in the same project, check names and save a new revision. A saved recipe contains the instructions, seed and schema version. Reproduce a run with the same source, configuration and locked dependencies.
6. In exploration choose **Create cleaned version**, then download Parquet or open the version preview. Output keeps parent and recipe UUIDs in version metadata. The upload, normalized parent and previous versions remain unchanged. Reload an older recipe or switch back to the source to change direction. Undo never deletes a published version.

## Operations

|Family|Behavior and parameters|
|---|---|
|Missing values|Mean and median by column, most frequent value, typed constant, KNN with configurable neighbors, forward fill and backward fill. Put missing-row removal first. It removes rows missing any selected feature. Column removal drops all selected columns. Empty numeric or mode inputs need a constant or removal.|
|Encoding|One-hot ignores unknown categories, ordinal uses sorted categories and −1 for unknowns, frequency uses observed training proportions and zero for unknowns. Classification label encoding returns the training class map. Supervised target encoding uses out-of-fold values for training and frozen training statistics for other partitions.|
|Scaling|StandardScaler, MinMaxScaler, RobustScaler and row-wise L2 normalization.|
|Outliers|IQR and population Z-score rules clip to learned fences. Winsorization clips both tails by a fraction. Fixed clipping uses explicit bounds. Isolation Forest adds an isolation_outlier indicator using a contamination fraction. Flags deserve review.|
|Features|Degree 2 or 3 polynomial expansion without bias, UTC year/month/day/weekday/hour extraction, equal-width ordinal bins, log1p, square root, square and absolute value. Log1p and square root require nonnegative inputs.|
|Selection|Greedy absolute Pearson filter retains earlier columns. VarianceThreshold removes low-variance features. Supervised SelectKBest uses classification or regression F tests. RFE uses logistic regression or ridge. PCA replaces selected inputs with components. Choose the number to retain.|
|Balance|One final classification step. Random oversampling and undersampling equalize class counts. SMOTE requires complete numeric features and more examples per class than neighbors. Balanced weights use n / (class count × class frequency) and leave rows intact. Phase 6 returns the weight map for a future estimator.|

The step vocabulary and bounds are in [schema.py](../backend/app/engines/preprocessing/schema.py). Operations use explicit allowlists. Never supply executable code or uploaded estimator objects. Keep feature expansions within the [ingestion limits](dataset-hub.md). KNN is limited to 10,000 fitting rows. The same two local worker slots, 18 CPU seconds, 25 seconds wall time, 3 GiB address space and 256 MiB output file limit apply. Reduce expensive steps or choose simpler imputation when a worker reaches its limit.

## Prediction boundary

- Use an original dataset version. The API refuses predictive requests against locally published exploratory derivatives. Files exported and uploaded again lose this lineage. Users must identify external preprocessing, entity IDs, post-outcome fields and domain-specific proxies. Prior exploratory work can influence feature choices.
- Predictive preview needs at least ten rows and complete labels. Classification needs 2–100 training classes and enough examples for the chosen split. Regression requires a numeric response. Exclude target and split keys before fitting. Row removal and backward fill are exploratory only.
- Split before recommending or fitting. Default proportions are approximately 60% training, 20% validation and 20% test, with stratification for independent classification rows. Identical feature rows are grouped by default. An explicit entity key takes precedence and keeps entities together. Group splitting needs at least five groups. Group sizes can change the proportions.
- Time mode sorts by a complete numeric or parseable timestamp key, keeping equal timestamps together in five consecutive blocks. The first three blocks train, followed by validation and test. This mode needs at least five distinct times. Forward fill uses earlier rows with the last training value as fallback within each held-out batch. Keep inference batches in time order. Random target cross-fitting is unavailable here. Combined group and time splits and forecasting gaps are outside this phase.
- The [engine](../backend/app/engines/preprocessing/pipeline.py) exposes split, recommend, fit_fold and Prepared.transform. Call fit_fold separately per training fold and use its returned X for training. Calling transform on training rows would bypass out-of-fold target encoding. Cross-fitting uses up to five seeded folds, or group-disjoint folds when needed. Refitting a recipe never reuses estimators from a prior run.
- The sklearn Pipeline uses ColumnTransformer for fitted estimators and ordered DataFrame steps for other operations. imbalanced-learn Pipeline samples only transformed training rows. Validation and test use the frozen feature pipeline, never a sampler. The UI returns only training examples and split counts. The server checks the held-out output schema and row counts. Saved predictive recipes do not create cleaned datasets, train a final model or report model metrics.

## Versioned API

Use the session and CSRF conventions in [API design](api-design.md). Let D denote /api/v1/projects/{project_id}/datasets and V denote D/{dataset_id}/versions/{version_id}/preprocessing.

|Request|Body and response|
|---|---|
|POST V/inspect?action=suggest|Configuration in, steps, reasons and fitting row count out|
|POST V/inspect|Configuration in, before, after, sizes, weights and labels out|
|POST V/save|Name and config in, recipe and comparison out|
|GET D/recipes/history?offset=0|Project revisions with source name, version, digest, config and timestamp, plus a more flag|
|POST V/apply/{recipe_id}|No body. Requires an exploratory revision saved on this version. Returns id, version_id and number.|

Example preview using compatible columns

```json
{
  "schema_version": 1,
  "mode": "explore",
  "seed": 42,
  "steps": [
    {"op": "median", "columns": [], "enabled": true},
    {"op": "iqr", "threshold": 1.5, "enabled": false}
  ]
}
```

Choose mode predict and provide target, task (classification or regression) and optionally time or group for a predictive recipe. Step parameters use k for counts, threshold for rules, lower and upper for clipping, and value for a constant. Type and scope errors return 422 and 404 respectively. A busy worker pool returns 429. A failed operation never publishes a partial dataset.
