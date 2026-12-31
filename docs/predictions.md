# Prediction Playground

## Running a prediction

Open a dataset and select **Predictions** or use **Open Prediction Playground** on a selected leaderboard model. Choose a version and a successful model. A star marks the final selection for a run. Other successful candidates, including baselines, remain available. Retrain models created before revision 681d440ba2fa. Their original artifact checksums are unknown.

- **Single prediction** starts with example development values per field. Those defaults can combine different records. Edit the values and run. The output includes the decoded prediction and the full class distribution where the estimator supports probabilities.
- **Bulk prediction** takes a comma-delimited UTF-8 CSV with one header row. Copy the displayed header. Order can vary. Omit targets and identifiers outside that schema. Limits are 1 MiB, 1,000 data rows, 256 fields and 2,048 characters per value. Invalid rows reject the batch. Blank values need preprocessing that accepts missing inputs. Boolean values accept true, false, 1 and 0. Use ISO dates and decimal points. The first 50 results are visible. Download the full CSV for all input values and outputs. Formula-like text is prefixed with an apostrophe for spreadsheet safety.
- **Model explainability** uses the original prediction's class unless you choose another. Select a field for dependence plots or use the most important one.
- **What-if simulator** copies the original inputs when opened. Edit the second record, then compare. Both rows share the same target score and background. The change is updated minus original, in probability units for probabilistic classifiers. A membership indicator changes by 1, 0 or −1 for hard assignments. Other inputs can change their contribution through interactions even when their values stay fixed.
- **Prediction history** lists the latest 50 successful runs per model. Reopen saved results without recomputing them. Inputs, scores, sampled values and explanations are private project data stored in PostgreSQL until cascade deletion. There is no automatic expiry.

## Serving contract

The API resolves ownership through the project, dataset, version, experiment, completed job and model. The training supervisor records SHA-256 hashes for its own allowlisted artifact names. Inference verifies the exact bytes in memory before loading Joblib. Neural inference also verifies the companion preprocessing file and restores the checkpoint with weights-only loading on CPU. The application never accepts a model upload or client path. A trusted host, application storage and database are required. Checksums cannot protect against an administrator who replaces both data and hashes.

The worker reorders fields according to the training plan and verifies tabular columns against the saved fitted pipeline. It calls the existing transform and prediction functions without fitting. Categories follow the pipeline's unknown-value behavior. DBSCAN and agglomerative models reuse the training worker's nearest-neighbor assignment proxy. Forecasts accept a single integer horizon from 1 through 365, measured from the end of the saved development history. They do not append observations or fit on the holdout. A batch of horizons queries the same rollout.

**Download model** returns a ZIP containing the fitted Joblib bundle or neural checkpoint and companion bundle, plus metadata.json with the model and version IDs, training options, ordered field types, class vocabulary, resolved tabular preprocessing, tuning parameters when applicable and checksums. Baselines and univariate forecasts can have empty preprocessing settings. The bundled objects contain learned state and may retain sensitive training values. Keep the archive private. Use the same application revision and locked Python environment for offline use. Never load an untrusted Joblib file.

## Reading the charts

Each inspection evaluates the fitted predictor in raw field space. Reversible value codes allow numeric maskers to substitute strings, timestamps and missing values before applying the saved preprocessing. The response is a numeric prediction, selected-class probability or a hard membership indicator. Indicators can conceal changes below the decision threshold.

A seeded sample of up to 48 development rows supplies reference values. The first six form the SHAP background. Global estimates use at most 16 observations, or six for wide tables. Forecasts instead use horizons 1–16 as a sensitivity grid, with horizon 1 as the reference.

- Through five fields the worker uses exact SHAP. Through 24 it uses permutation SHAP with three permutation cycles. It checks finite attributions and additive reconstruction. Forecasts, wider tables and incompatible explanations use a labeled ordered replacement path starting at the first reference row. This fallback depends on column order.
- Global importance averages absolute contributions. The summary shows the signed distribution and raw values on hover. The waterfall adds original-row contributions to the reference, grouping smaller terms. Dependence compares the chosen field with its contributions. The table lists all fields.
- Scikit-learn permutation importance averages three shuffles per field on up to 48 development rows for supervised tabular models with up to 32 fields. It reports accuracy decrease or MAE increase. It assesses the whole predictor, independent of the chosen explanation class. Values can be negative. These are in-sample diagnostics, unsuitable for ranking.
- Partial dependence replaces one field across the reference and averages the response at up to 12 observed values. An explicit averaging loop handles incompatible inspection APIs. Correlated features can yield implausible combinations. Small samples and approximate explanations can be unstable. None of these results demonstrate causation.

Two local subprocesses per API process can run concurrently. Each has a 60 CPU-second budget, 75-second wall timeout, 6 GiB address-space ceiling and a 4 MB serialized result cap. Complex models may exceed these bounds. Try smaller batches or a simpler model. Completed model selection and evaluation metrics are unchanged by prediction.
