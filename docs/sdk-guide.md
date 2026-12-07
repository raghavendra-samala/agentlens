# Python instrumentation

Install with `python -m pip install ./packages/python-sdk`. The import name is `agentlens`. Set AGENTLENS_API_KEY to a key from Settings. AGENTLENS_URL defaults to the local server in the examples.

```bash
python examples/workflows.py support
python examples/workflows.py research
python examples/workflows.py failing
```

The research example awaits two concurrent retrievals inside a parent agent span. The failing example records a tool timeout and preserves the original exception. The decorator instruments ordinary functions and coroutines. At the outermost level it opens a trace, and inside a trace it opens a child span. Each client owns its ContextVar. Await child tasks before closing the trace. Use copy_context when starting independent OS threads. The trace and span ID widths match OpenTelemetry conventions. The HTTP endpoint accepts AgentLens JSON. OTLP protobuf, gRPC and automatic cross-service propagation are outside this release.

A span yields a mutable record. Set input_tokens, output_tokens, model and provider on LLM calls. Set capture=True on the SDK and CAPTURE_PAYLOADS=1 on the web process to retain inputs and outputs. Redaction masks common credential keys in nested attributes. Avoid placing credentials in free text or names.

The SDK queues complete traces in memory, sends synchronously at batch_size or explicit flush and serializes concurrent flushes. Defaults are 16 traces per send, 256 queued traces, a three-second socket timeout and two retries with exponential delays. Transient failures retain the batch for the next flush. Permanent rejections and full queues increment dropped. Inspect both the return from flush/shutdown and dropped. Exit-time delivery requires an explicit shutdown. The buffer does not survive process termination. For async services, flush off the event loop and choose a batch size appropriate to latency requirements.

### LangChain or LangGraph

Wrap any public runnable interface inside an active trace. The adapter forwards config, inputs and return values to the runnable. It records a chain span for that invocation. To inspect individual graph nodes, instrument the node callables separately.

```python
from agentlens.integrations import ainvoke

with client.trace("research-graph"):
    result = await ainvoke(client, graph, {"question": "Summarize the policy"})
```

### OpenAI-compatible inference

`examples/openai_compatible.py` sends one chat completion to MODEL_URL with MODEL_NAME and MODEL_KEY. Running it opts into provider billing. The default examples and test suites use deterministic outputs. Configure optional judges separately on the worker and web process with JUDGE_URL (full chat completions endpoint), JUDGE_MODEL and JUDGE_KEY. Only enable this on a trusted installation whose datasets may be sent to that provider.
