# Architecture and storage

```mermaid
flowchart LR
    A[Python application] --> S[AgentLens SDK]
    S -->|Bearer key · JSON batches| I[Trace ingestion]
    B[Browser console] -->|Session and CSRF| Q[Django query and management API]
    I --> DB[(PostgreSQL / local SQLite)]
    Q --> DB
    W[Evaluation and alert worker] -->|Claim jobs and persist results| DB
    W -. Optional configured evaluator .-> J[OpenAI-compatible judge]
    B -->|Trace, session and experiment views| Q
```

The web process owns membership checks, ingestion validation and queries. The worker polls the same relational store. A submitted run survives a web restart. Each claim compares the previous attempt number and state. Results commit only while that attempt still owns the job. The worker reclaims expired 90-second leases and stops after three attempts. Scoring checks cancellation between cases, checks a 60-second budget at case boundaries and gives each judge request an eight-second socket timeout. An in-flight provider request can outlive cancellation. Replaying an interrupted judge job can incur additional provider charges.

## Storage model

```mermaid
erDiagram
    USER ||--o{ MEMBERSHIP : has
    WORKSPACE ||--o{ MEMBERSHIP : grants
    WORKSPACE ||--o{ PROJECT : contains
    PROJECT ||--o{ KEY : accepts
    PROJECT ||--o{ TRACE : owns
    TRACE ||--o{ SPAN : contains
    PROJECT ||--o{ DATASET : owns
    DATASET ||--o{ REVISION : snapshots
    REVISION ||--o{ RUN : evaluated
    PROJECT ||--o{ RULE : monitors
    RULE ||--o{ ALERT : emits
```

A session is a project-local grouping by external session ID. Each revision stores an immutable JSON case array, bounded at 500 cases. Each run stores its result array and latest human review. These two blobs keep replay and export atomic. Telemetry uses relational rows because it needs independent ingestion, filtering and aggregation. Composite uniqueness covers project plus trace ID and trace plus span ID. Indexes support newest traces per project, session lookup and model matches. A model filter selects matching trace IDs before aggregating all sibling spans.

Latency is end minus start in milliseconds. Percentiles use nearest rank. Model usage counts generation and embedding spans. Estimated prices use decimal arithmetic, per million input and output tokens and an effective date. An unknown billable component propagates to the aggregate. An empty billable set sums to zero. See `lab/prices.json` for rates and their source. A recorded replay target can supply its own measured latency, tokens and estimated cost in `usage[target]`. Missing replay measurements remain unknown.

## Decisions

1. **Django modular monolith and SQL.** Built-in session auth, CSRF and migrations reduce custom security code. PostgreSQL handles concurrent writers, uniqueness and transactional work claims. SQLite provides a single-file local mode. Its immediate write transactions serialize writers and avoid deferred lock upgrades.
2. **Database-backed worker.** One service handles evaluation leases and alert scans. The initial local workload does not justify a separate broker. A busy scan can delay other jobs, so keep the worker process separate from HTTP.
3. **Browser ES modules.** The console and API share one origin. DOM text nodes, native dialogs and form controls handle interaction. Development tooling checks JavaScript with TypeScript, ESLint and a bundle build. The actual app serves the checked modules directly.
4. **Dataset replay for offline comparisons.** Each case contains outputs captured for named targets. This holds the dataset and output artifacts fixed. Prompt labels identify the capture. The worker measures scoring time separately from supplied target latency. Optional judges contact only an operator-configured endpoint.
5. **First-write-wins telemetry.** The API accepts completed, immutable envelopes. An existing trace may receive additional spans. Its first header and the first content for each span ID are authoritative. Missing parents are allowed. Later parents resolve the tree. Self-links and cycles reject the transaction.

## Operating envelope

Overview and sessions materialize the selected time range in Python. Use narrower windows as volume grows. One incremental span upload reads the existing parent map to validate cycles. Time and space grow with span count. Use larger batches for related spans. At higher volume, profile PostgreSQL plans, introduce hourly rollups, paginate session groups and partition by time before considering a separate analytical store.
