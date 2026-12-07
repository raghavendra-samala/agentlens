"""Run one deterministic example through a live ingestion API."""

import argparse
import asyncio
import os
from agentlens import AgentLens


async def run(client, workflow):
    @client.instrument(kind="retrieval")
    async def retrieve(topic):
        await asyncio.sleep(0.01)
        return f"Handbook section: {topic}"

    with client.trace(workflow, session="example-conversation"):
        with client.span("orchestrate", kind="agent"):
            if workflow == "research":
                context = await asyncio.gather(retrieve("returns"), retrieve("shipping"))
            elif workflow == "failing":
                with client.span("lookup-ticket", kind="tool"):
                    raise TimeoutError("Synthetic tool deadline")
            else:
                context = [await retrieve("returns")]
            with client.span("compose-answer", kind="llm", provider="fixture", model="atlas-sim") as span:
                span.update(input_tokens=34, output_tokens=12, output="; ".join(context))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workflow", choices=["support", "research", "failing"])
    args = parser.parse_args()
    client = AgentLens(os.environ["AGENTLENS_API_KEY"], os.getenv("AGENTLENS_URL", "http://127.0.0.1:8000"))
    try:
        asyncio.run(run(client, args.workflow))
    except TimeoutError:
        print("Recorded the expected synthetic timeout")
    finally:
        if not client.shutdown():
            raise SystemExit("Delivery failed. Check the API address and service logs.")
