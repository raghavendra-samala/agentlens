import asyncio
from unittest import TestCase
from agentlens import AgentLens
from agentlens.integrations import ainvoke, invoke


class RunnableTests(TestCase):
    def test_public_invoke_interface(self):
        class Runnable:
            def invoke(self, value, config):
                return value + config["increment"]

            async def ainvoke(self, value, config):
                return self.invoke(value, config)

        client = AgentLens("fixture", capture=True)
        with client.trace("pipeline"):
            self.assertEqual(invoke(client, Runnable(), 2, config={"increment": 3}), 5)
            self.assertEqual(asyncio.run(ainvoke(client, Runnable(), 3, config={"increment": 2})), 5)
        spans = client.queue[0]["spans"]
        self.assertEqual([s["output"] for s in spans], [5, 5])
        self.assertTrue(all(s["kind"] == "chain" for s in spans))
