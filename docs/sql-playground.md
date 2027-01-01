# SQL Playground

Open a project, choose a dataset and follow **SQL Playground**. Select the version before asking a question. The schema explorer shows names, types and missing counts for that version. Selecting a field inserts a quoted identifier at the editor cursor.

## Choosing a provider

The default `SQL_PROVIDER=offline` works without model weights or a network connection. It uses a limited English grammar with column-name matching. The interface labels this mode **Offline · Question templates**. Use the names in your schema. Ambiguous matches require a more specific question or manual SQL.

For model-generated SQL, install [Ollama](https://ollama.com/) locally, start its service and pull a model that supports structured outputs. For example, run `ollama pull qwen2.5-coder:7b` and, if needed, start the service with `ollama serve`. Set these values in backend/.env and restart FastAPI.

```dotenv
SQL_PROVIDER=ollama
OLLAMA_ORIGIN=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5-coder:7b
SQL_TIMEOUT_SECONDS=12
```

Use a trusted origin without a path or embedded credentials. The API sends the question, column names, types and missing counts to the configured Ollama /api/generate endpoint. A correction can include previous generated SQL and a sanitized error. No dataset rows, query results, file paths or database credentials are included by the application. Avoid sensitive information in questions. A remote origin will receive this metadata. The app never switches providers on failure.

The model receives a constrained JSON response schema, temperature zero and a 1,024-token output budget. Each request uses a 15-second socket timeout. An invalid proposal gets at most one correction. A timeout, provider outage or second invalid query stops the attempt. Warm the model first on slower systems. The editor remains usable when Ollama is unavailable.

## Questions and results

|Example with matching columns|Offline interpretation|
|---|---|
|Show the top 10 products by revenue.|Sum revenue per product and rank descending.|
|Calculate average salary by department.|Average non-null salary in each department.|
|Show monthly sales trends.|Sum sales per month using one recognizable date field. Null or unparseable timestamps are excluded.|
|Find customers with the highest purchase value.|Rank customers by summed purchase value, returning up to ten by default.|
|Count missing values by column.|Subtract each field's non-null count from the row count. Empty strings are distinct from SQL NULL.|

**Ask and run** validates and executes generated SQL in one action. Review the exact SQL in the results or edit it. Check the chosen grouping, units and date field before using any answer. A valid query can still misunderstand a question. The editor uses a single relation named `dataset`.

```sql
SELECT "department", AVG("salary") AS "mean salary"
FROM dataset
WHERE "salary" IS NOT NULL
GROUP BY 1
ORDER BY 2 DESC
LIMIT 10
```

**Validate** checks the syntax policy and asks DuckDB to bind the query via EXPLAIN. **Run SQL** enforces the same policy independently. **Save query** validates and stores the statement for reuse on this version. Opening a bookmark fills the editor. Opening a history entry restores its saved result without rerunning it. The newest 50 successful runs are listed. The stored result includes the question, canonical SQL, provider, attempt count and bounded output. Saved statements can be removed. History persists until its dataset version is deleted.

The explanation describes operations from the parsed query and summarizes actual returned cells. Extrema describe only the returned rows. Date and numeric results suggest lines, pairs of numbers suggest scatter plots, and categorical measures or a single row of numeric metrics suggest bars. Bar charts show at most 40 bars. Empty or unsuitable results use a table. Exact decimals and integers outside JavaScript's safe range are returned as strings. CSV includes all returned rows. Formula-like text gets a leading apostrophe for spreadsheet safety.

## Enforcement and limits

1. The API checks the active owner, project, dataset and version on every operation including history, bookmarks and downloads. The client cannot supply a file path, relation mapping or provider origin.
2. Each query runs in a fresh Python subprocess with an explicit minimal environment. SQLGlot parses the DuckDB dialect. A recursive compiler emits only allowed operations and quotes identifiers and literals. DuckDB receives the rebuilt statement. User SQL never goes directly to the database.
3. The grammar permits one SELECT from dataset, DISTINCT, comparisons, arithmetic, boolean conditions, LIKE, ILIKE, null checks, WHERE, GROUP BY, HAVING, ORDER BY and LIMIT. Functions include COUNT, AVG, SUM, MEDIAN, MIN, MAX, LOWER, UPPER, ABS, DATE_TRUNC and selected CAST/TRY_CAST targets. No joins, subqueries, CTEs, relation aliases, windows, external scans, catalogs, DDL, DML, extension commands or arbitrary functions are exposed.
4. The worker verifies the version digest and ordered schema before registering the authorized Arrow table in an ephemeral DuckDB database. DuckDB external access, Python replacement scans, extension autoload and installation, community and unsigned extensions and disk spill are disabled. Configuration is locked. The worker uses process resource limits and DuckDB restrictions on a trusted local host. It does not provide OS-level sandboxing against compromised native libraries.
5. Two concurrent workers per API process, one DuckDB thread per worker, 256 MB DuckDB memory, 3 GiB process address space, 30 CPU seconds and a configurable 2–30 second wall timeout per SQL attempt including startup. A timeout kills the worker. The API limits SQL to 24,000 characters, 4,096 parsed nodes and depth 40. Results permit 256 columns, 1,000 rows and 1 MB of serialized row data. The output guard reads at most one extra row to detect truncation. Narrow oversized results with filters or aggregation.
