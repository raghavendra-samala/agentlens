# HTTP API

The dashboard uses same-origin session cookies. First GET `/` for a CSRF cookie. Send its value in `X-CSRFToken` for JSON POST requests. API keys authorize only `POST /v1/traces`. Project and record identifiers in the URL always resolve within the authenticated user's workspace.

| Route | Method | Purpose |
|---|---|---|
| /auth/register, /auth/login | POST | username and password |
| /auth/logout | POST | End the browser session |
| /api/projects | GET, POST | List accessible projects, create a workspace or create a project inside workspace_id |
| /api/p/{id}/settings | GET, POST | Key prefixes, issue/revoke, rename, set editor or viewer for an existing account |
| /api/p/{id}/overview | GET | Operational aggregates, trends, model distribution and recent executions |
| /api/p/{id}/traces | GET | Search, filter, sort and page through 25 rows at a time |
| /api/p/{id}/traces/{uid} | GET | Trace, original span timestamps, payload fields and parent links |
| /api/p/{id}/sessions | GET | Session summaries |
| /api/p/{id}/datasets | GET, POST | List datasets or append an immutable JSON/CSV revision |
| /api/p/{id}/revisions/{rid} | GET | Export versioned cases as JSON |
| /api/p/{id}/runs | GET, POST | Recent 200 runs, available evaluators, enqueue, cancel or review |
| /api/p/{id}/runs/{rid} | GET | Results and optional ?baseline=run_id comparison |
| /api/p/{id}/alerts | GET, POST | Rules and history, create, toggle or acknowledge |
| /health/live, /health/ready | GET | Process health and database readiness |
| /metrics | GET | Membership-scoped Prometheus text gauges using a browser session |

### Ingestion

Send a Bearer project key, JSON content type and a body such as the following. All timestamps require UTC offsets. IDs are lowercase nonzero hexadecimal strings, 32 digits for traces and 16 for spans. Valid span kinds are llm, agent, retrieval, tool, embedding, chain and custom.

```json
{"traces":[{"uid":"11111111111111111111111111111111","name":"routing","start":"2026-01-01T00:00:00Z","end":"2026-01-01T00:00:01Z","environment":"local","session":"s1","spans":[{"uid":"2222222222222222","kind":"tool","name":"lookup","start":"2026-01-01T00:00:00Z","end":"2026-01-01T00:00:01Z","status":"ok"}]}]}
```

One transaction accepts up to 100 trace envelopes, 1,000 spans per envelope, 10,000 spans per trace and 1 MiB per HTTP request. The response reports inserted spans. Replaying accepted IDs is safe. A conflict preserves the original content. Invalid items roll back the whole batch. Clients may retry timeouts, 429 and temporary 5xx failures with the same identifiers. The in-process rate limiter counts 35 authentication or 600 other POSTs per source IP per minute. Query filters include days (1–365), model, environment, session, status and q. Sort by start, cost or duration.

### Datasets and evaluators

POST a name and cases array, or an existing dataset id and replacement cases to append a revision. For CSV, send format=csv and the CSV string as cases. Required columns are id, input, expected and outputs. The outputs cell contains a JSON object. An optional metadata cell contains JSON. See `examples/support-routing.json` for a documented routing vocabulary and explicit target outputs.

| Evaluator v1 | Input and decision |
|---|---|
| exact | Compare JSON output and reference |
| normalized | Case-fold and collapse whitespace before comparison |
| contains | Find normalized reference in normalized response |
| schema | Validate output against metadata.schema, a bounded safe subset of JSON Schema |
| fields | Require all metadata.required keys on an object |
| length | Check response length against metadata.min and metadata.max |
| rules | Fraction of nonempty metadata.keywords present |
| relevance, groundedness, completion, tool-correctness, quality | Ask the configured judge for a score and explanation |

Scores range from zero to one. Binary evaluators return a pass/fail explanation. Invalid rule configuration fails the run. The schema subset permits type, required, properties, items, enum, minimum, maximum, minLength, maxLength and additionalProperties. Remote references, regexes and combinators are unsupported. The judge records its model, rubric version, temperature, usage and an estimate when configured pricing is available. Judge scores express model judgment. Human reviews record a score, note and reviewer separately. The CLI gates mean candidate score and mean score drop.
