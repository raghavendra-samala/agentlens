# Reproducing the local measurements

Run `python benchmarks/run.py --sizes 32 128` after installing the runtime requirements. The script uses a disposable SQLite file and a real loopback Waitress server with eight threads. It stops its own server and writes JSON to benchmarks/results/local.json. Use --output to preserve an earlier run. POSTGRES_HOST must be unset.

The recorded machine reported Windows build 26300, Intel Family 6 Model 140, eight logical CPUs, Python 3.10.0, SQLite 3.35.5, Django 5.2.20 and Waitress 3.0.2. Timing uses perf_counter. Payload construction occurs before ingestion timing. The HTTP timer includes client encoding, request handling, commit and reading the response. Each configuration starts with one warm-up trace, clears prior traces, then sends one measured workload. The random seed is 42. Each trace has four nested spans. The server uses SQLite immediate transactions and a 20-second busy timeout.

| Traces | Batch | Clients | Traces/s | Spans/s | Ingest p50 / p95 / p99, ms |
|---:|---:|---:|---:|---:|---|
| 32 | 1 | 1 | 35.67 | 142.68 | 30.215 / 39.022 / 52.384 |
| 32 | 16 | 1 | 290.03 | 1160.10 | 48.215 / 61.449 / 61.449 |
| 32 | 1 | 4 | 38.50 | 153.98 | 91.501 / 161.167 / 195.148 |
| 128 | 1 | 1 | 38.76 | 155.04 | 28.632 / 34.817 / 37.563 |
| 128 | 16 | 1 | 277.39 | 1109.57 | 52.697 / 82.954 / 82.954 |
| 128 | 1 | 4 | 37.46 | 149.82 | 99.178 / 199.686 / 282.231 |

At 128 traces, batching sixteen records amortized HTTP and commit overhead. Four clients writing individual traces raised the p95 request time with little change in throughput. SQLite serializes writes. These timings alone do not isolate disk, scheduler and application costs.

After each workload, the runner warms each query endpoint once and measures twelve authenticated reads. In the 128-trace batch run, trace-query p50/p95/p99 were 31.498/36.297/36.297 ms. Overview p50/p95/p99 were 16.435/24.477/24.477 ms. Across 1,000 instrumented trace-plus-span iterations with transport stubbed, the SDK median was 0.012 ms. Across 100 deterministic eight-case evaluator iterations the median was 0.017 ms. Each inner benchmark has one warm-up. SDK timings exclude application work and network I/O. Evaluation timings exclude job claims and persistence.

Short runs have few tail observations, especially with batching. Percentiles use nearest rank and may equal the maximum. CPU temperature, endpoint protection and other laptop workloads can change results. PostgreSQL throughput, multi-host latencies, long-run saturation and paid provider execution remain unmeasured. [Raw machine-readable observations](../benchmarks/results/local.json)
