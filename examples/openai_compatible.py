"""Opt-in real inference. Set MODEL_URL, MODEL_NAME, MODEL_KEY and AGENTLENS_API_KEY."""

import json
import os
from urllib.request import Request, urlopen
from agentlens import AgentLens


def main():
    client = AgentLens(
        os.environ["AGENTLENS_API_KEY"], os.environ.get("AGENTLENS_URL", "http://127.0.0.1:8000")
    )
    try:
        with client.trace("provider-example"):
            model = os.environ["MODEL_NAME"]
            with client.span("chat-completion", "llm", model=model, provider="openai-compatible") as span:
                payload = {"model": model, "messages": [{"role": "user", "content": "Name one planet."}]}
                req = Request(
                    os.environ["MODEL_URL"],
                    data=json.dumps(payload).encode(),
                    headers={
                        "Authorization": "Bearer " + os.environ["MODEL_KEY"],
                        "Content-Type": "application/json",
                    },
                )
                with urlopen(req, timeout=20) as response:
                    result = json.load(response)
                usage = result.get("usage", {})
                span.update(
                    input_tokens=usage.get("prompt_tokens"), output_tokens=usage.get("completion_tokens")
                )
                print(result["choices"][0]["message"]["content"])
    finally:
        client.shutdown()


if __name__ == "__main__":
    main()
