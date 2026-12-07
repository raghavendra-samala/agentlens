# AgentLens Python SDK

Instrument synchronous and asynchronous Python workflows and export completed traces to a self-hosted AgentLens server. Install this directory with pip. The SDK uses only the Python standard library at runtime.

```python
import os
from agentlens import AgentLens

client = AgentLens(os.environ["AGENTLENS_API_KEY"])
with client.trace("example"):
    with client.span("lookup", kind="retrieval"):
        result = {"category": "support"}
client.shutdown()
```

The [instrumentation guide](https://github.com/raghavendra-samala/agentlens/blob/main/docs/sdk-guide.md) covers decorators, concurrent tasks, bounded buffers, retries, privacy and optional provider integrations.
