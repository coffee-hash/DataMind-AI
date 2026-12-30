# Dataset Hub

Open **Projects → your project → Open datasets**. Only the project owner can read or change a dataset. Each import creates a new UUID. To append an immutable version, open Details → Upload new version or choose an existing dataset in the upload destination list. Use the version picker to view an earlier snapshot. Renaming applies to the dataset as a whole. Confirming deletion removes every version and its files. Deleting a project also deletes all its datasets.

## Sources

- Drag one file into the upload area or use the file chooser. The progress bar tracks actual browser transfer. Parsing and validation follow the transfer. Wait for the preview before closing the tab.
- CSV needs a header, unique names, a consistent record width and comma, tab, semicolon or pipe separators. Quoted fields are supported. Detection tries UTF-8 with optional BOM and BOM-marked UTF-16, then a charset heuristic with Windows-1252 for short legacy input. Verify the detected encoding and delimiter in Details. For ambiguous input, re-export as UTF-8. Empty cells become missing. Numeric inference can remove leading zeros. Use typed Parquet for identifiers that must remain strings.
- JSON accepts an array of flat records or an object of equal-length column arrays. Nested fields, repeated keys and mixed incompatible types are rejected.
- Excel supports XLSX. Select **List sheets**, choose a worksheet and import. The first row supplies names. Only cached formula results are read. Recalculate and save the workbook before uploading. Macros are rejected.
- SQLite accepts .sqlite, .sqlite3 and .db. Export a self-contained backup with any WAL changes checkpointed. Choose **List tables**, then an ordinary table. The importer opens an immutable, read-only connection, disables trusted schema and attachments, and authorizes only reads of that selected table. Views, virtual tables and arbitrary SQL are excluded.
- Workbook and database discovery discards the staged file. The browser sends the same file again with your selection. The original download contains **the entire source file**, including other sheets or tables.
- Parquet is validated and rewritten as compressed Parquet with inferred scalar types. The normalized version has no source metadata. Supported values are text, integer, float, decimal, boolean, date, timestamp, time and null. NaNs become nulls. Use the original download to recover the exact input bytes.
- **Dataset library** copies Iris, Wine, Diabetes, Breast Cancer Wisconsin and Digits from scikit-learn without network access. Source and attribution information is available in the corresponding scikit-learn dataset descriptions. Review licensing before redistribution.
- **Generate data** uses seeded scikit-learn classification or regression. The number of rows includes copies. The feature count excludes the generated target. Classification requires enough informative features and nonduplicate examples for each class. Imbalance moves probability toward the first class. Classification noise sets the probability of random label reassignment. Regression noise sets the standard deviation of additive target noise. Outliers shift selected feature rows by ten units in random directions. Missingness is sampled across feature cells. Copies are drawn from these perturbed rows and all rows are shuffled. Percentages can vary slightly after rounding and duplication. The target is never masked. The same seed, settings and locked environment reproduce the generation. Settings are recorded in Details.

## Optional external import

Only use a dataset if its license and any applicable usage terms allow your intended use. Review the source, attribution, size and license on OpenML before downloading. Run this optional local command from backend with the reviewed numeric OpenML ID in OPENML_ID and a new output filename.

```sh
uv run python scripts/import_openml.py "$OPENML_ID" "$HOME/reviewed.parquet" --license-reviewed
```

The script uses scikit-learn's fetch_openml and writes a standalone Parquet file. Select it in the project upload page. The flag records your acknowledgement for this invocation. It does not verify the license. Preserve any required attribution separately. The script runs outside the API parser limits, so choose a trusted small tabular dataset. No API endpoint accepts external URLs. Keep downloaded files outside source control.

## Inspection and limits

Preview reads one server-side page at a time. Choose a header for ascending or descending sort. Use Apply to search all columns and optionally filter one column by substring, equality, comparison or missingness. Search and contains are case-insensitive literal matches. Comparisons use the column type. The preview shows at most 512 characters per value and marks missing values. Clear resets the query. Normalized downloads always contain the complete version. Details shows column order, types, missing counts, source options, dimensions and the Parquet SHA-256 digest.

Use Linux with Python 3.12 or 3.13 and a local filesystem. Configure UPLOAD_LIMIT_MB from 1 to 100 MiB, default 100. Restart the API after changes. The Next.js proxy buffer is configured to 101 MB. The API checks declared and streamed size independently. The importer accepts up to 250,000 rows, 256 columns, five million cells, 64 KiB per text cell and 256 MiB decoded data. Synthetic inputs allow 10–100,000 rows, 1–100 features and 2–20 classes, within the same cell cap. Limits are ceilings. Compressed or complex inputs may exhaust worker resources sooner.

Each import runs synchronously in a short-lived subprocess. Linux resource limits cap address space at 3 GiB, CPU at 18 seconds and individual file writes at 256 MiB. The parent enforces a 25-second parsing timeout and two concurrent imports per API process. The subprocess inherits no application environment secrets. It runs under the local host account, without OS-level filesystem isolation. The preview engine uses one DuckDB thread, a 512 MB memory setting and no disk spill. Keep the service local and use trusted sources.
