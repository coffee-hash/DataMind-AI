# Project reports

Open **Projects → project → Open reports** or use the project sidebar. Choose an academic, business analytics, technical machine learning or executive template. Changing templates resets the section selection. Use **Select all** to see all 26 sections. Choose up to five versions and twenty successful models from completed jobs on those exact versions.

The summary defaults to computed facts. To replace it, enter a summary of up to 4,000 characters and mark any AI-generated interpretation. Author text and the project description are supplied content. Reports do not send data to a language model. Review project objectives, SQL text, field names, predictions and author content before sharing.

## Evidence

- Preview uses stored quality checks or profiles the version on first use. It reads the current score settings, observed values, sample size and seed. Outliers are review candidates.
- The latest ten saved recipes and applied operations are identified separately. Automatic and saved dashboard results use the version's default scope and saved chart filters. For readability, the report includes up to three compatible chart series per version with up to twelve points each. Histograms and pies use bars, areas use lines. Missing counts are separate. The underlying values appear in tables.
- Business insights use up to three recent SQL summaries and their queries. Empty sections are omitted and listed in preview. A selection with no available evidence needs a different section or source.
- Comparisons use validation scores within one training run, with ties, metric direction and any recorded final choice. Test results are separate. Select experiments, optimization and deep learning to include available settings, seeds, trials and up to 100 recorded epochs. Predictions include up to twenty outputs from the latest run per model. Explanations show up to ten features from the latest explanation or simulation.
- The preview streams progress and creates a server-side draft limited to 3 MB of serialized JSON. Drafts older than a day are pruned on the next successful preview in that project. Saving preserves the preview, including the version identifiers and Parquet digests. History can reopen or delete a report. Removing a source dataset deletes all associated reports. Removing a project deletes its reports. Already downloaded files remain on your device.

## Formats

The web preview uses Plotly. ReportLab PDF includes numbered pages. Jinja2 HTML includes offline SVG charts and linked contents. OpenPyXL creates one sheet per included section with native charts. CSV groups tables under repeated section and source headers and protects formula-like text. Narrative-only selections do not offer CSV in the UI. The nbformat notebook reproduces the captured tables using Python and pandas from embedded JSON. It does not require raw records or retrain models.

See [installation](../README.md) and the [HTTP contract](api-design.md).
