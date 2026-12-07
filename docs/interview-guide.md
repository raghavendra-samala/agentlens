# Explaining AgentLens

## Thirty seconds

A failed agent response can hide several successful retrievals, a slow model request and one bad tool call. AgentLens records their real timing and parent relationships, then lets an operator move from a dashboard metric to the individual failure. A separate evaluation worker replays versioned response sets so a prompt change can be checked case by case. The demonstration runs locally with synthetic data and no paid credentials.

## Two minutes

Start with the research example. A context variable holds the active trace and span in each Python task. Two retrievals inherit the same parent and run concurrently. The SDK records both timestamps on each operation, buffers the completed trace and sends it with a project key. The API resolves that key to one project, validates the complete batch and inserts trace and span rows in a transaction. Database uniqueness makes a lost acknowledgement safe to retry. The trace inspector lays spans out in elapsed wall-clock coordinates.

The console uses session authentication and workspace membership. The overview aggregates stored records, includes all sibling spans of a model-matched trace, and preserves unknown costs. The evaluation path freezes named target outputs inside an immutable dataset revision. A database-backed worker claims a run, scores each case, then commits the result only if it still owns the attempt. A comparison exposes the invoice-routing regression. The CLI enforces a threshold without requiring a live inference provider. One database supplies persistence, job recovery and project isolation. At substantially higher volume, the first things to measure are analytics range scans, write contention and span tree validation.

## Questions you can answer from the code

| # | Question | Answer |
|---:|---|---|
| 1 | What is the unit of an execution? | A trace holds the external ID, interval, environment, session and outcome. Operations within it are independently identified spans. |
| 2 | Why PostgreSQL? | Transactions, composite uniqueness, indexes, connection pooling and row locks support ingestion and durable job claims without another persistence service. |
| 3 | Why keep SQLite? | A developer can run the same migrations and API against one local file. Its single-writer behavior is a measurable trade-off. |
| 4 | Why Django? | The app uses session auth, password hashing, CSRF, migrations and ORM filtering together. Separate services for these concerns would add boundaries to secure. |
| 5 | Which parent does an async retrieval inherit? | The current task's ContextVar contains the parent span ID. Sibling coroutines inherit the same initial context and restore their own previous token on exit. |
| 6 | Does a new OS thread inherit it? | The caller needs explicit context propagation, such as copy_context. A trace should wait for the operations it owns. |
| 7 | What wire format is accepted? | Completed JSON envelopes with 128-bit trace IDs, 64-bit span IDs, explicit parent links and offset-aware timestamps. Native OTLP transport is future work. |
| 8 | How are duplicates resolved? | Project/trace ID and trace/span ID are unique. Under the trace lock, existing span IDs are excluded from insertion. First accepted content wins. |
| 9 | Can a child arrive before a parent? | Yes. The child keeps its parent ID. The renderer shows it at the root until the parent is present. Cycles in the combined parent map reject the batch. |
| 10 | What happens on partial batch failure? | The transaction rolls back. Retrying the same valid identifiers after a transient database failure is safe. |
| 11 | How does SDK buffering work? | A bounded deque stores completed traces. A lock protects queue operations and a second lock serializes network flushes. Explicit shutdown flushes the final partial batch. |
| 12 | What if delivery fails? | A retryable network or HTTP failure retains the batch after bounded attempts. A permanent rejection or capacity overflow increments dropped. The application exception propagates normally. |
| 13 | How does the waterfall show concurrency? | Each bar begins at its timestamp relative to the earliest observed start. Its width is its own elapsed time divided by the observed trace extent. |
| 14 | What does P95 mean here? | Sort elapsed times and take nearest rank ceil(0.95 × N). A small window can make P95 equal the maximum. |
| 15 | How do cost estimates work? | Multiply input and output counts by their per-million decimal rates, apply the effective date and sum. A missing price or count for a billable operation yields unknown. |
| 16 | Why filter model membership before aggregation? | Joining only matching model spans would drop sibling tool and retrieval spans. A subquery selects traces, then the outer query counts all their spans. A fixture checks this. |
| 17 | Which indexes matter first? | Project plus descending start supports recent execution queries. Project plus session supports drill-down. Model plus trace supports membership lookup. |
| 18 | How does authorization differ by client? | Browser sessions prove user identity and require membership. Ingestion accepts only a random project key and derives the project server-side. |
| 19 | Why store only a hash for keys? | Random high-entropy secrets can be looked up by digest. The API returns the secret once, stores its digest and prefix, and checks revocation on use. |
| 20 | How does payload privacy work? | SDK and server capture must both permit payloads. Structured sensitive keys are redacted. Free text remains an operator responsibility. |
| 21 | How are datasets versioned? | An edit inserts a new revision containing a validated case snapshot. Runs refer to the original revision, so later edits cannot change a past run's inputs. |
| 22 | What is a target? | A named set of recorded outputs within a revision. Each case must provide the requested target. Optional measured usage travels with the target. |
| 23 | Which evaluation is free to reproduce? | The support-routing fixture uses normalized matching over eight labeled synthetic requests. Seven candidate responses match, and the baseline matches all eight. |
| 24 | How do you test evaluators? | Test known positive and negative inputs, malformed schema rules, fractional keyword scores, CSV parsing, judge output validation and the CLI's failing threshold. |
| 25 | How is a job claimed? | A conditional update checks state, lease and old attempt number, increments the attempt and sets a 90-second lease. Losing claimants skip that job. |
| 26 | What if the worker crashes? | Its lease expires and another attempt can reclaim it. A stale worker cannot publish after the attempt number changes. Three unsuccessful attempts exhaust recovery. |
| 27 | Can a run be cancelled? | The user can cancel queued or running jobs. The worker checks state between cases and fences the final update. An already running provider request can finish. |
| 28 | What does the judge record? | Judge model, prompt version, temperature, usage when available, estimated price when known, score and explanation. A model's opinion can disagree with human review. |
| 29 | What counts as a regression? | The comparison joins stable case IDs across completed runs on the same revision and evaluator version. A perfect baseline case falling below one is a newly failing case. |
| 30 | What happens if cost data is missing? | The UI shows Unknown. Scores and scoring latency remain comparable. Missing measurements cannot silently make one target appear cheaper. |
| 31 | How are alerts deduplicated? | Each rule has a sliding observation window and last-fired timestamp. The worker checks them under a transaction and suppresses repeat events during the cooldown. |
| 32 | What did benchmarking show? | In the recorded 128-trace SQLite run, batching 16 increased throughput from 38.76 to 277.39 traces/s. Individual request p95 increased for the larger payload. |
| 33 | Why does throughput rise even when batch latency rises? | One HTTP request and one transaction cover sixteen traces. The benchmark reports time per request and completed traces per second separately. |
| 34 | What would change at one million traces per day? | Measure burst sizes, spans per trace, storage growth, ingest retries and query plans. Add retention partitions and precomputed aggregates. Separate reads or a column store only after measuring the remaining bottleneck. |
| 35 | What boundaries remain? | The queue is in memory on the client, rate limiting is per web process, analytics materialize selected windows, schema rules are bounded, and replay does not automatically call a live target. |
| 36 | How would you demo it? | Show Overview, filter to error traces, inspect a failed span, compare baseline with candidate, then run the CLI gate. Use the actual waterfall and failing invoice case as evidence. |

For source-level follow-up, read lab/telemetry.py, lab/queries.py, lab/evaluations.py, lab/scoring.py and the SDK client. The benchmark report documents the hardware, workload sizes and limitations.
