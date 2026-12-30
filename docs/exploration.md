# Exploration studio

Open **Dataset Hub → Explore** or choose **Explore** in a dataset preview. The dataset and version controls include original uploads, generated data and cleaned versions owned by this project. Analysis always reads the selected immutable Parquet file. No data is sent to an external visualization or language service.

## Working with a dashboard

- **Automatic EDA** proposes distributions, counts, grouped categorical comparisons, date trends, correlations, scatter or box plots and missingness views where supported. Suggestions consider the filtered types, non-null counts and distinct counts. They favor varying numeric measures and categorical series with 2–12 levels. They use the first eligible columns in storage order. Use the sliders on a card to change its choices or bookmark it for the saved dashboard.
- **Global filters** intersect up to six rules. Apply them to recompute automatic insights, saved plots, descriptive statistics and tests. Reset to return to the whole version. These filters belong to the current view. To retain conditions on a saved visualization, add chart filters in the builder. Those rules also intersect. Validation on save checks the chart independently of temporary filters.
- **Chart builder** lets you configure a title, dimensions, columns, grouping, calendar period, filters and aggregation as appropriate. Preview before saving. Saved specifications can be customized and saved as another card. All observations used by a plot must have values for its required variables, except the missingness matrix. The matching row count is before this exclusion.
- **Saved dashboard** holds up to 12 charts per version. Use arrows to move cards and confirm deletion to remove a card. PostgreSQL stores the specification and order. Reopening a saved view recomputes data against the same version. Deleting a dataset removes its charts.
- Hover for values. Drag to zoom and double-click to reset on Cartesian charts. Use PNG to export at the specified dimensions. The interactive view adapts its width to the screen. Chart data provides a tabular alternative with up to 100 plotted rows.
- **Statistics** gives observation counts, missingness, distinct counts, a mode with its frequency, numeric mean, sample standard deviation, minimum, 5th, 25th, 50th, 75th and 95th percentiles and maximum. Quantiles use linear interpolation. Date ranges appear in the minimum and maximum columns. Mode ties show one observed value. Nulls are excluded from descriptive statistics except missing counts.
- **Hypothesis tests** uses the global filters. Choose the test and the columns, then review the sample, exclusions, assumptions, effect and caveats with the result. Use independent observations. Treat findings from repeated interactive tests as exploratory. The p-values are unadjusted. Correlations and significant results do not demonstrate causation.

## Calculations and limits

|View|Calculation|
|---|---|
|Histogram|Full filtered counts in at most 30 shared, equal-width numeric bins. Constant columns use a single bin.|
|Bar and pie|Group by X and optionally color for bars. Use row count or a numeric Y with sum, mean, median, min or max. Bars show up to 30 largest aggregates per series. Pie requires at most 30 nonnegative slices with a positive total.|
|Line and area|Ordered aggregates over X. Choose original values or UTC day, week starting Monday, month or year. Up to 300 evenly spaced groups per series are retained after computing aggregates.|
|Scatter and bubble|Two numeric measures, plus a nonnegative size variable for bubbles.|
|Box and violin|A numeric measure and optional group. Shape and quartiles in the plot reflect displayed observations.|
|Correlation heatmap|2–16 numeric columns. Pearson measures linear association. Spearman uses ranks for monotonic association. Each cell uses pairwise complete rows. Fewer than three shared observations or a constant series leave a blank. Hover for pair counts.|
|Pair plot|2–4 numeric columns, complete cases across the selection, with diagonal distributions and off-diagonal scatter plots.|
|Missing value matrix|Up to 24 columns. Each row is identified by its one-based position in the stored dataset. One means missing and zero means observed.|

Scatter, bubble, box and violin views sample up to 1,200 complete observations in total. Pair plots sample up to 350. Missing matrices sample up to 200. Heatmaps sample up to 10,000 filtered rows before pairwise exclusion. Samples use seed 42 without replacement and are labeled. Rare groups may be absent. Color grouping is limited to 12 levels. Numeric plots and computations use binary64 precision. Labels can be shortened to 120 characters. Stored timestamps and dates are supported. A text column is treated as temporal when all observed strings have an ISO date prefix and parse successfully. No conversion changes the source.

## Tests

|Method|Inputs, null and interpretation|
|---|---|
|welch|Numeric X and two independent groups Y. Two-sided test of equal means with unequal variances allowed. The raw effect is the difference in means in first-appearance order.|
|anova|Numeric X and 2–30 independent groups Y. One-way F test of equal means under common variance. Eta squared is between-group variation divided by total variation. Follow-up comparisons would be needed to identify differing groups.|
|chi2|Two categorical variables with 2–40 observed levels each. Pearson independence test without continuity correction and Cramér’s V. The response flags expected counts below five.|
|shapiro|Shapiro–Wilk W tests normality with at least three observations. Uses at most 5,000 with seed 42.|
|normaltest|D’Agostino–Pearson K² tests normality via skew and kurtosis with at least eight observations. Below 20, kurtosis approximations are less reliable.|

Mean comparisons require two or more complete observations in each group, approximately normal residuals and some within-group variation. Review outliers before interpreting either result. Normality tests require a varying continuous variable. Small samples limit power. Very large samples may flag minor departures. The studio reports test statistics instead of inventing an effect size for normality. A nonsignificant result does not prove the null.

## API

Append /explore to /api/v1/projects/{project_id}/datasets/{dataset_id}/versions/{version_id}. Follow the [authentication and CSRF contract](api-design.md). The [request schema](../backend/app/engines/eda/schema.py) lists all supported fields. No arbitrary expressions, SQL, JavaScript or Plotly layouts are accepted.

|Request relative to the exploration root|Input and response|
|---|---|
|POST at root|Optional filters in a JSON object. Returns rows, stats, insights, automatic and saved cards.|
|POST /preview|Chart and optional global filters. Returns config, rows, series and notes.|
|POST /test|Method, x, optional y and filters. Returns statistic, p, n, excluded, groups, effect, assumptions and warnings.|
|POST /charts|Chart specification only. Validates and creates a card, returning 201 and id.|
|PATCH /order|Array of every saved card UUID in ids, each exactly once. Returns the new order.|
|DELETE /charts/{id}|Returns 204 on successful deletion.|

Example preview for a dataset with user-selected fields

```json
{
  "filters": [],
  "chart": {
    "kind": "line",
    "x": "Order date",
    "y": "Units",
    "aggregation": "sum",
    "period": "month",
    "title": "Monthly units",
    "width": 900,
    "height": 420
  }
}
```

Filter objects use column, op and value. Operators are equals, contains, gt, lt, missing and present. Contains performs a literal case-insensitive match. The last two ignore value. Invalid combinations return 422, foreign scopes 404, inconsistent card IDs 409 and busy workers 429. The existing bounded local worker performs filtering, aggregation, sampling and inference. Automatic insights are computed from statistics. This release has no durable job queue.
