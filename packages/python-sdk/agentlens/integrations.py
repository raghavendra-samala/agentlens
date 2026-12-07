"""Wrap the public invoke/ainvoke interface of LangChain and LangGraph runnables."""


def invoke(client, runnable, value, *, name="runnable.invoke", config=None):
    with client.span(name, kind="chain") as span:
        span["input"] = value
        result = runnable.invoke(value, config=config)
        span["output"] = result
        return result


async def ainvoke(client, runnable, value, *, name="runnable.ainvoke", config=None):
    with client.span(name, kind="chain") as span:
        span["input"] = value
        result = await runnable.ainvoke(value, config=config)
        span["output"] = result
        return result
