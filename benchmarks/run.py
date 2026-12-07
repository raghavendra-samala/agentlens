"""Loopback HTTP measurements against a fresh, disposable SQLite database."""

import argparse
import json
import os
import platform
import random
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "packages/python-sdk"))


def timed(fn):
    start = time.perf_counter()
    fn()
    return (time.perf_counter() - start) * 1000


def distribution(samples):
    from lab.queries import percentile

    return {
        k: round(percentile(samples, p), 3) for k, p in (("p50_ms", 0.5), ("p95_ms", 0.95), ("p99_ms", 0.99))
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", type=int, nargs="+", default=[32, 128])
    parser.add_argument("--output", type=Path, default=ROOT / "benchmarks/results/local.json")
    args = parser.parse_args()
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as data:
        os.environ["AGENTLENS_DATA"] = data
        os.environ["DJANGO_SETTINGS_MODULE"] = "console.settings"
        if os.getenv("POSTGRES_HOST"):
            raise SystemExit("Unset POSTGRES_HOST for disposable SQLite benchmark")
        from agentlens import AgentLens

        os.environ.setdefault("AGENTLENS_LOG_LEVEL", "WARNING")
        import django

        django.setup()
        from django.core.management import call_command
        from django.test import Client
        from django.contrib.auth.models import User
        from django.db import connections
        from django.utils import timezone
        from waitress import create_server
        from console.wsgi import application
        from lab.accounts import workspace
        from lab.management.commands.seed import envelope
        from lab.telemetry import issue_key
        from lab.scoring import evaluate

        call_command("migrate", verbosity=0)
        user = User.objects.create_user("benchmark")
        client = Client()
        client.force_login(user)
        headers = {"Cookie": client.cookies["sessionid"].OutputString().split(";")[0]}
        project = workspace(user, "Benchmark")
        secret = issue_key(project)
        server = create_server(application, host="127.0.0.1", port=0, threads=8)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.effective_port}"
        rng = random.Random(42)

        def send(batch):
            req = Request(
                url + "/v1/traces",
                data=json.dumps({"traces": batch}).encode(),
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + secret},
            )
            with urlopen(req, timeout=30) as response:
                return json.load(response)

        def read(suffix):
            with urlopen(
                Request(url + f"/api/p/{project.pk}/" + suffix, headers=headers), timeout=20
            ) as response:
                json.load(response)

        results = []
        try:
            for size in args.sizes:
                for batch_size, concurrency in ((1, 1), (16, 1), (1, 4)):
                    project.trace_set.all().delete()
                    inputs = [envelope(rng, i, timezone.now()) for i in range(size)]
                    send([envelope(rng, 0, timezone.now())])
                    batches = [inputs[i : i + batch_size] for i in range(0, size, batch_size)]
                    start = time.perf_counter()
                    with ThreadPoolExecutor(concurrency) as workers:
                        samples = list(workers.map(lambda b: timed(lambda: send(b)), batches))
                    seconds = time.perf_counter() - start
                    assert project.trace_set.count() == size + 1
                    queries = {}
                    for endpoint in ("traces", "overview"):
                        read(endpoint)
                        queries[endpoint] = distribution([timed(lambda: read(endpoint)) for _ in range(12)])
                    results.append(
                        {
                            "traces": size,
                            "spans": size * 4,
                            "batch": batch_size,
                            "clients": concurrency,
                            "requests": len(batches),
                            "traces_s": round(size / seconds, 2),
                            "spans_s": round(size * 4 / seconds, 2),
                            "ingest": distribution(samples),
                            "queries": queries,
                        }
                    )
            sdk = AgentLens("unused", capacity=2000, batch_size=100)
            sdk._send = lambda batch: None

            def instrument():
                with sdk.trace("overhead"):
                    with sdk.span("child"):
                        pass

            instrument()
            overhead = distribution([timed(instrument) for _ in range(1000)])
            cases = json.loads((ROOT / "examples/support-routing.json").read_text())
            evaluate(cases, "baseline", "normalized")
            grading = distribution(
                [timed(lambda: evaluate(cases, "baseline", "normalized")) for _ in range(100)]
            )
            record = {
                "os": platform.platform(),
                "cpu": platform.processor(),
                "logical_cpus": os.cpu_count(),
                "python": platform.python_version(),
                "sqlite": sqlite3.sqlite_version,
                "django": version("django"),
                "waitress": version("waitress"),
                "workloads": results,
                "sdk_trace_one_span_no_network": overhead,
                "eight_case_evaluation": grading,
            }
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(record, indent=2) + "\n")
            print(json.dumps(record, indent=2))
        finally:
            server.close()
            thread.join(timeout=2)
            connections.close_all()


if __name__ == "__main__":
    main()
