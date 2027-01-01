# Phase 13 • Dataset assistant

## Start a conversation

Open a dataset preview, select **AI assistant**, then choose a dataset version. Pick a suggested question or type one. Enter sends a question and Shift+Enter starts a new line. Each conversation stays on a single version. Switching versions opens that version's history. A first question creates the thread and computes a profile if one is missing. Cold model imports and profiling large tables can take several seconds.

The source drawer shows evidence excerpts and version numbers. The answer can include a sortable, searchable table and inline Plotly chart. Filtering the table leaves the chart based on the original answer. Reopen a thread to see stored answers, or request a fresh answer after running another analysis. The last 20 messages load first. Use **Earlier messages** for older turns. Rename and deletion actions are in the conversation header.

## Local configuration

Use the [local setup](../README.md) and update the database with `uv run alembic upgrade head` from backend. The default `ASSISTANT_PROVIDER=offline` supports guided English questions with a deterministic planner. It requires no API key, network or model download. Local embeddings default to a Sentence Transformers bag-of-words module with a vocabulary built for the current turn. This works best with exact column names and shared terminology. A pretrained local encoder improves synonym matching.

For generative planning, install [Ollama](https://ollama.com/) on the same host. Select a local model that supports structured JSON outputs. For example, use `ollama pull qwen2.5-coder:7b`, start the service with `ollama serve` if needed and warm the model. Set these values in backend/.env and restart the API.

```dotenv
ASSISTANT_PROVIDER=ollama
OLLAMA_ORIGIN=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5-coder:7b
# Optional directory containing a complete, trusted local Sentence Transformers model
# ASSISTANT_EMBEDDINGS=/absolute/path/to/all-MiniLM-L6-v2
```

The assistant accepts only 127.0.0.1 or [::1] for Ollama. Run a trusted local-only service with cloud features disabled. Never proxy this origin to an external service. The assistant rejects cloud-suffixed models and has no external provider fallback. SQL Playground uses its own SQL_PROVIDER choice. The assistant invokes the restricted SQL worker directly. Local encoder loading disables remote code and requests local files and safetensors. Provision trusted weights separately. Restart after changing the encoder.

## What the tools do

|Question or action|Tool and evidence|
|---|---|
|Summarize my dataset|**get_dataset_summary** shows shape, types, inferred semantic descriptions, distinct values and missing counts.|
|Statistics for a named column, then “And the median?”|**get_column_statistics** uses stored profiling calculations and can reuse the previous column.|
|Which fields have missing values?|**get_missing_values** sorts exact counts and charts the results.|
|What problems exist in my dataset?|**get_data_quality_report** reads weighted checks, units, sample labels and recommendations.|
|How should I handle missing values?|**recommend_preprocessing** proposes options by observed coverage and type. It does not edit the version.|
|Top 10 groups by measure or one SELECT from dataset|**execute_validated_sql** enforces [Phase 12 policy](sql-playground.md). Review generated SQL before interpreting measures.|
|Show monthly revenue trends, plot a field or chart the prior query|**generate_chart** uses restricted SQL or profile histograms. Monthly templates need an unambiguous date field.|
|Which model performed best?|**compare_models** ranks the latest completed experiment on its validation metric. Baselines remain eligible. No comparisons across splits or selection on test data.|
|Why is my model overfitting? Show its parameters.|**get_model_metrics** uses saved metrics, hyperparameters or the largest paired learning-curve point. It defaults to the validation leader. A gap alone cannot explain the cause.|
|Which features influence my predictions?|**explain_prediction** reads the latest saved explanation and reports its method, sample size and contribution ranking. Generate an explanation in Predictions first. Associations cannot establish causation.|
|Train a model targeting a named column|**request_model_training** prepares a decision tree and baseline plan with a suggested task. Verify the target, features, splits, seed and budget. Use the separate confirmation button to start. AutoML Studio supports custom plans.|
|Summarize my complete project|**generate_report** builds a downloadable Markdown brief with the project description, dataset count and available evidence for this version. Other versions' data stays outside the report.|
|Show my last SQL query result or preprocessing history|**lookup_evidence** presents matching stored evidence. Unsupported requests return an abstention.|

## Retrieval and generation

1. Resolve the signed-in owner, project, dataset and version. Verify the stored profile digest against the authorized version. Build one LangChain Core Document per logical fact group, up to 1,000 characters each. Sources include project description, version schema, per-column statistics, quality, missing values, strong Pearson correlations, saved EDA configurations, up to ten recipes and ten charts, eight recent SQL summaries, the latest completed training configuration and its candidates, and the latest saved prediction explanation. The project description serves as project documentation. No arbitrary files are scanned.
2. Partition by owner, project, dataset, version UUID and dataset digest. Compute normalized CPU embeddings in batches of 32. The offline vocabulary has at most 4,096 tokens. Create an isolated in-memory ChromaDB collection with an opaque random name and telemetry disabled. Store only vectors, keys and the scope hash. Filter by scope before indexing, in the query and when accepting results. Retrieve up to six hits with cosine distance below 0.90. Discard the collection after the turn. Rebuilding each turn makes changes visible without stale caches or a persistent second copy.
3. In Ollama mode, LangChain Core formats untrusted evidence separately from the system instructions. Planning receives field names, up to four previous questions, the last validated call and bounded matching excerpts. An allowlisted Pydantic schema restricts the tool, arguments and citation keys. A second constrained generation chooses a heading and relevant supporting facts for eligible answers. The server combines the verified answer with verbatim selected evidence. Generated free-form arithmetic or arbitrary tool names cannot become facts. Offline mode uses the same analytical functions and handles common follow-ups through the preceding call.
4. Approved functions supply the numbers. There is no Python evaluator, shell or dataset-write capability. SQL is subject to the same AST compiler, authorization, subprocess and resource limits as the SQL Playground. No raw result table is supplied to the language model. Names, questions, aggregate excerpts, summary text and local generated SQL may still be sensitive. Treat retrieved text as untrusted. The UI permits a limited Markdown subset without raw HTML, images or links. Keep downloaded reports private.
5. FastAPI streams NDJSON progress during processing, then verified text chunks and a final structured answer. Raw model tokens stay private until validated. Two concurrent assistant turns per API process are supported. Ollama uses a 35-second socket timeout per request. A failed provider request reports an error. No silent provider switch occurs.
6. Recheck the session, dataset and conversation sequence before committing a pair of messages and a tool record. Only the latest pending proposal can start training. A locked row and the existing AutoML transaction prevent replay. The confirmation endpoint accepts only a boolean true and loads the stored plan. It never accepts a replacement plan. Conversation deletion removes messages and tool records while preserving independent training jobs. Version deletion cascades through the conversation records.

## Verification

From backend, run `uv run pytest -q tests/unit/test_assistant.py tests/integration/test_datasets.py::test_assistant`. With a live UI and API configured for offline mode, run `npm run e2e -- --grep "Assistant grounds"` from frontend. The automated provider tests exercise controlled HTTP responses. To verify a local Ollama installation separately, select Ollama, ask for a named column's mean, compare it against the profile, inspect the source and request a training proposal without confirming. Verify that AutoML shows no new job.
