# User guide and demonstration script

Start the [local services](installation.md). This walkthrough follows the project journey test. It uses artificial observations so you can inspect the results without sharing personal data. Create a demo CSV in an empty directory with Python, or use your own data and substitute your column names.

```sh
python3 - <<'PY'
import csv
with open("revenue-demo.csv", "x", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["revenue", "label"])
    for i in range(120):
        writer.writerow([i if i % 20 else "", int(i >= 90)])
PY
```

The label is intentionally derived from revenue to make the exercise easy to verify. Scores from this example have no business significance.

|Step|Demonstration|What to inspect|
|---|---|---|
|1|Register at /register with an email and a unique password.|Account creation|
|2|Sign in at /sign-in.|Private projects area|
|3|Create a project called Revenue review.|Project details and Dataset Hub|
|4|Choose Upload dataset, select the CSV and import.|Version 1 with 120 rows and two columns|
|5|Open data quality and select label as the target.|Six missing revenue cells and a 90 to 30 class split|
|6|Open Preprocess, add median imputation on revenue, preview, save and apply the exploratory recipe.|A separate cleaned version. Reopen version 1 and save a predictive recipe using the same step and label as target.|
|7|Explore version 2 and inspect the suggested charts. Save a distribution.|Filtered counts and chart notes|
|8|Return to version 1. Train a binary decision tree and KNN with revenue as input, the predictive recipe, accuracy and two folds.|Live progress and majority baseline|
|9|Open Evaluate & optimize.|Compare validation scores from the same run. Accuracy can hide minority errors, so inspect recall as well.|
|10|Tune the decision tree with grid search and two trials. Select the tuned tree for this demonstration.|Trial history and selection|
|11|Open Deep Learning Studio on version 1. Train an ANN with one eight-unit layer and two epochs.|Training and validation traces. Two epochs illustrate the controls only.|
|12|In Prediction Playground choose the tuned tree and enter revenue 102.|The predicted label and any available probabilities|
|13|Explain the prediction for revenue.|Local contributions and model sensitivity. Feature importance cannot establish causality.|
|14|In SQL Playground on version 1 ask “Count missing values by column.”|Inspect the generated query. The result should be six for revenue and zero for label.|
|15|Ask the assistant “What problems exist in my dataset?”|Review the cited quality evidence. A proposed training operation requires separate confirmation.|
|16|Open project Reports. Choose the academic template, both versions, the tuned tree and ANN. Preview, save, download the PDF and reopen the history entry.|Version labels, separate run results, predictions and the skipped section list|

## Working with other data

- For classification, import Iris or Wine from the library. Use Diabetes for regression. Select the target from the actual schema and exclude post-outcome fields.
- For clustering, omit the target and choose meaningful customer measures. For forecasting, choose unique ordered dates and a numeric series. Keep future observations outside training.
- Use version 1 or another original import for modeling. An exploratory fill can learn from the whole dataset. Predictive recipes fit on each training fold. Preserve the source version for reproducibility.
- Use batch CSV prediction for repeated inputs. Review [input contracts](predictions.md), download outputs, then consult [report limits](reports.md) before sharing. Deleting a dataset removes associated reports and artifacts.

Run the automated equivalent from backend with `uv run pytest -q tests/integration/test_datasets.py::test_project_journey`. The test uses authenticated API requests and a real training WebSocket. Browser tests exercise the UI in separate sessions.
