# Operations

## Startup and configuration

The Compose service order is secret initialization, PostgreSQL readiness, Django migrations and web readiness, then worker startup. Run `docker compose ps` and `docker compose logs web worker` to diagnose startup. The web service publishes port 8000 on loopback. Run `curl http://127.0.0.1:8000/health/ready` for a database check. The live probe is /health/live. Requests carry X-Request-ID and JSON log entries with a route template, status and elapsed time. Set AGENTLENS_LOG_LEVEL to adjust verbosity.

For native development use Python 3.12 and Node 24 for frontend tooling. On PowerShell activate a virtual environment with `.venv\Scripts\Activate.ps1`, or call its python.exe directly. On macOS/Linux use `source .venv/bin/activate`. The app serves its assets directly, so Node is optional for running it. For browser tests use the Playwright browser installer, or set CHROME_PATH to a compatible installed Chromium executable. On Linux CI use `python -m playwright install --with-deps chromium`.

Native settings use AGENTLENS_DATA (default .local) for SQLite and the signing key. Set POSTGRES_HOST and POSTGRES_PASSWORD or POSTGRES_PASSWORD_FILE to use database agentlens with user agentlens. Run `python manage.py migrate` before starting the web process. Keep the worker and web service on the same database. For isolated demo reseeding, run `python manage.py seed --username demo2 --seed 24`. Use --count for a smaller fixture. Passwords are generated at seed time unless AGENTLENS_DEMO_PASSWORD is provided. Existing accounts are protected against reseeding.

CAPTURE_PAYLOADS defaults to zero. The Compose .env file can set it before startup. For a private TLS deployment, terminate HTTPS at a trusted reverse proxy, set HTTPS_ONLY=1, select ALLOWED_HOSTS explicitly and configure secrets and backups outside the source tree. Review the threat model before allowing remote access.

## Common symptoms

| Symptom | What to check |
|---|---|
| An evaluation stays queued | Run the worker. Check its database configuration, health and logs. worker --once processes one attempt. |
| No recent traces | Check project, time window, environment, key revocation and SDK dropped count. Flush or shut down the SDK. |
| Inputs are missing | Enable capture in both SDK and server for future records. |
| Cost is unknown | Check token counts, model name and tariff effective date. Historical estimates are captured at ingestion. |
| POST gets 403 | Use a session CSRF token and an editor/owner role for writes. Key changes require owner. |
| transient 503 on ingestion | Retry with identical IDs after the database recovers. |
| A compare request returns 400 | Choose completed runs using the same revision, rule and evaluator version. |
| The port is occupied | Change the host port in Compose and set AGENTLENS_URL for the examples. |

## Retention and recovery

`python manage.py prune --days 30` previews expired traces across the installation. Add --apply to delete those traces and their spans. Dataset revisions, run results and alert history remain until their owning records are removed. A privileged database operator performs backups and retention. An ingestion key cannot delete records.

For PostgreSQL run `docker compose exec db pg_dump -U agentlens -d agentlens -Fc -f /tmp/agentlens.dump` and `docker compose cp db:/tmp/agentlens.dump ./agentlens.dump`. Protect the resulting file as sensitive. Restore into a newly provisioned empty database with `pg_restore --exit-on-error --no-owner -U agentlens -d agentlens /path/to/agentlens.dump`. Keep the existing installation intact until the restored instance passes a trace-count and login check. Back up the signing secret separately if sessions must survive. For SQLite stop the web process and worker and copy the entire data directory. Restore to a fresh directory and point AGENTLENS_DATA at it. The project does not provision an external endpoint.
