# Data quality reports

Open **Projects → Open datasets → Quality**. From Details or Preview, choose a version and open **Data quality**. The first visit automatically profiles the selected version. The report covers the entire version regardless of preview filters. Reopening it loads the saved results. Changing the classification target or saving weights updates this version's assessment and leaves both files untouched.

Use **Inspect columns** under a recommendation or select a name in the searchable table to change the distribution. The chart has a bin-count list and a frequency summary. The table scrolls horizontally on narrow screens. Use the score breakdown for the rule, evidence, weight, points and reasons for skipped checks. Recommendations are ordered by deduction, then affected fraction.

## Statistical conventions

- All uploads, samples and generated datasets share the immutable Phase 4 Parquet reader. Dimensions are rows × columns. Memory is the decoded Arrow table size in bytes, independent of compressed disk size and process memory. Type totals use stored types. Integers, floats and decimals count as numeric. Dates, times and timestamps count as temporal. The remainder, including booleans and untyped nulls, count as categorical.
- Missing means a stored null. Ingestion normalizes floating NaN to null. Literal strings that remain in the stored file, including whitespace, are values. Duplicates are exact matches on every stored column including null positions. Each repeated group of size n contributes n − 1. A dictionary index per column preserves exact equality without using display labels.
- Observed means non-null. Cardinality is distinct observed values divided by observed count. The table also exposes distinct count and the inspector includes the count seen exactly once. Frequency ties use the first observed value. The report includes the number of tied modes and the eight most frequent labels. Display values are capped at 120 characters. Counts are computed before truncation.
- Extrema follow the stored type, including lexical text order. Numeric summaries use binary64 arithmetic, linear quartiles, sample standard deviation and variance (n − 1), adjusted skewness from three observations and bias-corrected excess kurtosis from four. Large integers and decimals can lose precision in computed statistics. Undefined or overflowing measures return null and display as a dash. Constant columns have no shape statistics. Histograms use 12 equal-width bins or one for a constant, with the right edge included in the last bin.
- Text type inference and pairwise Pearson correlations use the same reproducible random subset without replacement. Its size is the minimum of the row count, 10,000 and floor(1,000,000 / column count). Seed 42, sample size and per-check sampling flags travel with the report. A banner marks estimates and their possible contribution to the score. Rare patterns may be missed. Other checks and column statistics use all rows.
- Semantic labels are hints, including potential identifiers, discrete integers, continuous measurements and date-like or numeric text. They never cast stored values. Review domain conventions before interpreting any flag. This report is descriptive. Future model preprocessing must learn parameters from training partitions only.

## Scoring policy

For each applicable check, compute 100 × hits / eligible total × weight / sum of applicable weights. Subtract the sum from 100. The result is bounded from 0 to 100. Allocate hundredths to the largest fractional remainders so displayed deductions reconcile to the rounded total. For example, if the only positive weights are missingness at 30 and duplicates at 20, rates of 10% and 5% deduct 6 and 2 points, yielding 92.

|Check key|Default weight|Hits and denominator|
|---|---:|---|
|missing|30|Null cells / all cells|
|duplicates|20|Excess identical rows / rows, with at least two rows|
|constant|10|Columns with one distinct observed value / columns with observations|
|near_constant|5|Columns with a dominant share ≥95% / varying columns|
|high_cardinality|0|Text columns with at least 50 distinct labels and cardinality ≥50% / observed text columns|
|potential_id|0|Columns with cardinality ≥98% / integer or text columns with at least ten observations|
|invalid|15|Nonmatching observations / tested text entries in columns with at least five tested observations and ≥80% matching a decimal number or ISO date or timestamp pattern|
|variants|10|Columns with distinct labels matching after case folding and whitespace normalization / observed text columns|
|outliers|5|Values strictly outside Q1 − 1.5 × IQR through Q3 + 1.5 × IQR / observed numeric values in varying columns with at least four observations|
|correlations|5|Pairs with absolute Pearson r ≥0.9 / pairs with finite r and at least three joint observations|
|imbalance|5|One if the largest observed class has at least four times the smallest count, otherwise zero, over one eligible target|

Choose a classification target explicitly. The system treats non-temporal columns with 2–100 distinct observed values as eligible when selected. Do not select a regression response. Missing labels are excluded. No target, ineligible targets and empty denominators are N/A and contribute no weight. Zero-weight checks can still make recommendations. Weights are integers from 0 through 100. Keep at least one applicable weight positive. **Use defaults** fills the form and **Save weights** persists it.

## API and persistence

Use the [authenticated API](api-design.md) at /api/v1/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}/profile.

- GET returns null before first analysis or the saved response.
- POST with {} computes a missing profile or returns the existing one unchanged. The optional target is a zero-based column position. Send null to clear it. Omit weights to retain the existing policy. Supplying a weights object replaces the policy with defaults plus any specified overrides. Omit target to preserve the selection. Example body for a version with at least two columns

```json
{"target":1,"weights":{"missing":40,"potential_id":0}}
```

The envelope contains version_id, digest (the recorded Parquet SHA-256), created_at (initial computation) and report. The report provides rows, width, memory, types, missing, missing_percent, duplicates, duplicate_percent, columns, correlations, tested_pairs, correlation_limit, sample_size, seed, target, score, defaults, weights, active_weight and checks. Each check includes key, title, rule, hits, total, unit, affected column indices, N/A reason, sampled flag, weight, deduction and recommended action. Column positions also index correlation endpoints a and b. See the [client schema](../frontend/src/features/profiling/report.ts) for rendered fields.

Each request validates owner, project, dataset and version. POST also checks origin and CSRF. The first computation runs in the shared local subprocess pool with two slots, 18 CPU seconds, 25 seconds wall time and 3 GiB address space per process. It reads normalized Parquet only. Rechecking ownership under the project lock prevents publication after deletion. One row per version stores statistics and the latest assessment. PostgreSQL cascades deletion with the version. Protect database backups like dataset files because extrema, labels and examples may contain sensitive values.

Foreign or missing resources return 404. Invalid positions, weights, or a failed worker return 422. Busy workers return 429. Retry a busy request after another import or analysis finishes. There is no background queue or automatic cleaning.
