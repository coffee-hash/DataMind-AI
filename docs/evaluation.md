# Model evaluation and optimization • Phase 9

## Using the workspace

1. In **AutoML Studio**, open a completed training run and choose **Evaluate & optimize**. The dataset sidebar also offers **Evaluation**. History lists the latest 30 jobs on the version. Choose a training row to configure a new evaluation or an evaluation row to revisit results.
2. Leave the tuning boxes empty to compare the original configurations. To search, check one or more successful non-baseline algorithms and choose GridSearchCV, RandomizedSearchCV or Optuna. Choose 1–30 trials per algorithm and a 5–1,800 second total wall-clock limit. A single local worker handles training and evaluation. Cancellation and hard limits can leave partial results.
3. Start the run. Check **Best by validation**, change **Rank by** and inspect model settings. Ranking is stable on ties, uses only available validation metrics and places undefined scores last. Reranking changes the display. Tuning always uses the source training objective.
4. Compare up to two models using the checkboxes. Uncheck one to replace it. Review validation means, fold scores, diagnostic plots, timing and serialized size. A failed model keeps its own status. Select a successful model in a completed evaluation to save the final choice. Selection can be changed later and is scoped to that evaluation.

## Evaluation boundary

Phase 8 stores development fits and a single winner's test score. Scoring those fits on their own development rows would be optimistic. The evaluation worker verifies the version digest and replays the original algorithm settings, preprocessing recipe, seed, group policy, test fraction and folds from the source job. The worker reconstructs partitions using the same Phase 8 code and locked environment. Only development rows enter search, fitting, diagnostics and selection. Each trial fits transforms and sampling anew within each fold. Forecasting uses expanding windows. The final fit of each successful configuration uses all development rows. The worker saves a new artifact and leaves the source files unchanged. It never loads uploaded model files.

Phase 9 does not issue another test score. The original Phase 8 score belongs to the original winner only. The same validation folds guide search and ranking, so the best score can be optimistic. Use fresh independent observations to confirm performance after repeated selection. A saved choice designates a fitted model. It does not deploy it or start inference.

## Reading the numbers

Each metric is an unweighted mean across validation folds and must be defined on every fold. The charts and confusion matrix describe the last validation fold. Curves use up to 300 points and prediction plots use up to 500 observations, evenly selected in row order. Fold metrics use full validation rows except for the silhouette cap.

|Task|Higher is better|Lower is better|Interpretation|
|---|---|---|---|
|Classification|Accuracy, balanced accuracy, precision, recall, macro F1, ROC-AUC|Log loss|Precision, recall and F1 use equal class weights and zero for undefined class ratios. AUC averages one-vs-rest scores when all fitted classes are present. ROC and precision-recall plots show the second sorted class for binary classification or the first five classes for multiclass. SVM margins support AUC. Log loss requires probabilities.|
|Regression|R²|MAE, MSE, RMSE|Residuals are actual minus predicted. Inspect their mean, population standard deviation and scatter for systematic bias. Constant outcomes can make R² undefined.|
|Clustering|Silhouette, Calinski-Harabasz|Davies-Bouldin|Use transformed rows. Exclude noise and reject partitions with over half noise or insufficient populated clusters. Silhouette samples up to 2,000 rows. The Phase 8 nearest-neighbor proxy assigns unseen DBSCAN and agglomerative rows.|
|Forecasting|—|MAE, RMSE, MAPE (%)|Use chronological recursive forecasts. Omit MAPE when a validation actual is zero. Near-zero actuals can produce large percentages.|

Training time measures the final development fit including preprocessing. Total time also covers cross-validation, diagnostics, search when enabled and serialization. Latency averages batch transform and prediction milliseconds per row across validation folds. Hardware, batch size and caching affect comparisons. Size measures compressed Joblib bytes including split metadata.

Learning curves fit 40%, 70% and 100% of the final fold's training partition against the same validation window. Forecasts use trailing training histories and omit in-sample scores. Infeasible subsets may be skipped. Training curves are resubstitution scores and can be optimistic. A training advantage above 0.1 score units or 20% of validation error flags possible overfitting. Otherwise, failing to improve on a baseline can indicate underfitting. These are heuristics, not diagnoses.

## Search design

Each algorithm varies one bounded parameter. The exact value lists live in `backend/app/engines/ml/search.py`. Examples include regularization strength, tree depth, neighbor count, cluster count, DBSCAN radius, moving-average window and ARIMA autoregressive order. The trial cap is limited to the number of choices. Grid search spans an evenly spaced subset of list positions. Random search samples without replacement. Seeded Optuna TPE uses categorical choices, may revisit values and can prune on intermediate validation means. Failed or pruned trials have no score. Trial history for scikit-learn searches becomes available once the search returns. A hard timeout can interrupt the current search before its history is recorded.

Tuned gradient boosting uses six rounds of patience with internal validation. Tuned XGBoost calibrates tree count with a training-only subset, then refits the fold. Lag XGBoost uses a chronological internal split. Small folds or insufficient class support may require the default tree budget. Search curves plot the objective against the varied parameter, with booleans shown as 0 or 1.
