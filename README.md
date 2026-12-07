# AgentLens

AgentLens is a self-hosted observability and evaluation console for Python AI applications. Follow a failed tool call through its parent spans, see which model consumed the tokens, then replay a versioned dataset to find which cases changed across prompt configurations.

![AgentLens overview with synthetic trace volume, success rate, latency, estimated cost and recent executions](docs/screenshots/overview.png)

## Run it locally

Requires Docker with the Compose plugin. The console binds to loopback. The database password and session signing key are generated on first startup and kept in local volumes.

```bash
git clone https://github.com/raghavendra-samala/agentlens.git
cd agentlens
docker compose up --build -d
docker compose exec web python manage.py seed
```

Open [the console](http://127.0.0.1:8000). Sign in as **demo** with the password printed by the seed command. Seed only after web readiness succeeds. The worker automatically scores the two queued runs and evaluates alert rules. Registration creates an independent empty workspace. No provider account is needed.

**Explore the example.** In Traces, filter status to Error and open an execution. Select a red operation in the waterfall. In Experiments, compare the baseline and candidate routing runs. The invoice request changes from billing to account. In Alerts, acknowledge the synthetic error-rate incident. The default seed writes 220 traces with 880 spans across six workflows. Use `--seed`, `--count` and a fresh `--username` for another sample.

## Instrument an application

Install the SDK with `python -m pip install ./packages/python-sdk`. Generate a project key in Settings and set AGENTLENS_API_KEY in your environment.

```python
import os
from agentlens import AgentLens

client = AgentLens(os.environ["AGENTLENS_API_KEY"])
with client.trace("support-routing", session="ticket-42"):
    with client.span("load-policy", kind="retrieval"):
        policy = {"refunds": "billing"}
    with client.span("route", kind="tool") as span:
        span["attributes"] = {"queue": policy["refunds"]}
delivered = client.shutdown()
```

Run `python examples/workflows.py research` to see two overlapping retrievals. The support and failing examples use the same entry point. [Instrumentation and provider examples](docs/sdk-guide.md)

## How it fits together

```mermaid
flowchart LR
    SDK[Python SDK] -->|JSON batches| API[Django ingestion and query API]
    UI[Browser console] <-->|Session + CSRF| API
    API <--> DB[(PostgreSQL)]
    DB <--> Worker[Evaluation and alert worker]
    Worker -. configured judge .-> Provider[Model provider]
```

- **Observe executions.** Filter by project, environment, model, time or status. Search trace names and IDs, compare latency percentiles and inspect sessions, model usage and estimated cost.
- **Investigate failures.** The waterfall uses real start and end times, preserving overlapping operations. The inspector shows attributes, error details and optionally captured payloads. [Waterfall screenshot](docs/screenshots/waterfall.png)
- **Evaluate changes.** Import JSON or CSV, version a case set, replay named outputs, apply deterministic or optional model-based evaluators and record human review. Compare quality changes and individual failures.
- **Monitor thresholds.** Error-rate, p95 latency, estimated-cost and evaluation-degradation rules produce persistent, acknowledgeable incidents with a cooldown.

Django, PostgreSQL, psycopg pooling and Waitress run the service. The console uses ES modules checked with ESLint and TypeScript. A separately installable standard-library SDK uses context variables for nested synchronous and asynchronous instrumentation. SQLite is supported for development. [Architecture and database decisions](docs/architecture.md) · [API reference](docs/api-reference.md)

## Gate a regression

```bash
docker compose exec web python manage.py regress examples/support-routing.json --candidate baseline
docker compose exec web python manage.py regress examples/support-routing.json
```

The first command passes. The second intentionally exits with status 1. The candidate gets seven of eight cases correct and loses 0.125 mean score. Use `--min-score` and `--max-drop` to set thresholds. The included Actions workflow tests both exit paths.

## Measured performance

On a Windows laptop using SQLite, the 128-trace loopback workload ingested **38.76 traces/s** with individual requests and **277.39 traces/s** with batches of 16. Each trace contained four spans. The latter run handled **1,109.57 spans/s**. These are short local runs with eight batch requests. [Methodology, percentiles and raw results](docs/benchmarking.md)

## Development and verification

```bash
python -m venv .venv
# Activate .venv using your shell, then run:
python -m pip install -r requirements-dev.txt -e ./packages/python-sdk
python -m playwright install chromium
python manage.py migrate
python manage.py seed
python -m waitress --listen=127.0.0.1:8000 console.wsgi:application
```

In a second terminal with the same environment, run `python manage.py worker`. Use `python -m coverage run manage.py test tests` and `python -m coverage report` to run the backend, SDK and real-browser suite. For frontend checks run `npm ci`, `npm run lint`, `npm run typecheck`, `npm run format:check` and `npm run build`. [Operations and troubleshooting](docs/operations.md) · [Security](SECURITY.md) · [Interview guide](docs/interview-guide.md)

## Limits and roadmap

The SDK buffers in process. OTLP wire ingestion and automatic cross-process propagation are future work. Offline experiments replay supplied outputs. Live target generation belongs in the instrumented application. The default tariffs price synthetic models only. Single-process rate limits and in-memory analytics over the selected time window suit local and small-team installations. Planned improvements include indexed time-bucket rollups, shared rate limits and a durable exporter.

Original code and synthetic fixtures are available under the [MIT license](LICENSE).
