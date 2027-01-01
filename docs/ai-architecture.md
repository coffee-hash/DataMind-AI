# Grounded assistant

Use an optional LangChain orchestration layer over typed retrieval and aggregate tools. Default to local Ollama and local Sentence Transformers. Gemini requires a server-side API key and explicit per-project consent before transmitting minimized evidence. Never fail over to external services automatically.

1. Authorize an immutable version. Build short documents for schema, definitions, approved aggregate summaries and completed analyses. Exclude raw rows, sensitive examples and secrets. Attach project, version, source ID, digest and chunk ordinal. Hash the manifest including embedding model revision.
2. Embed locally in bounded batches. Use a separate persisted Chroma collection per scoped index. Publish its database pointer only after successful indexing. Rebuild on source or model changes. Old threads remain pinned to their index until removal.
3. Resolve thread → index → project on every question. Retrieve top matching chunks with mandatory metadata filters, recheck ownership and digest in PostgreSQL and apply an evidence threshold. Restrict conversation history and cache keys to the same scope. Never accept a collection name from a prompt.
4. For numerical questions validate a structured plan containing only allowed measures, group columns, typed filters and limit. Compile from an allowlist to bounded DuckDB aggregates on the authorized version. Bind values, quote verified identifiers, suppress small groups and return evidence IDs. No arbitrary SQL, Python, network, shell, write tools or agent loops.
5. Treat dataset text, names and retrieved documents as untrusted data. Send a bounded context with evidence IDs and explicit abstention instructions. Validate structured answers and citations against the supplied evidence. Render escaped text. Display exact computed values from tools. Reject invented sources or unsupported answers.
6. Store the answer and citations with the job. On missing evidence ask for clarification. On timeout, provider failure or disabled AI show an actionable state while manual exploration stays available. Remove collections, caches and message history on purge.

Evaluate retrieval recall on curated questions, exact aggregate agreement, citation validity, abstentions, prompt injection and cross-user canaries. Use deterministic provider doubles in tests and a separate opt-in local end-to-end check. Never record prompts in telemetry.

## Phase 12 • Natural language SQL

The [SQL Playground](sql-playground.md) is a separate version-scoped workflow. It uses configurable Ollama generation or offline templates, SQLGlot validation and compilation, and one-use restricted DuckDB workers. Computed results and the query AST supply the explanation. The retrieval and citation architecture above remains planned.
