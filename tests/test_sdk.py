import asyncio
import unittest
from unittest.mock import Mock

from agentlens import AgentLens


class SDKTests(unittest.TestCase):
    def setUp(self):
        self.client = AgentLens("fixture", retries=0)

    def test_parallel_context(self):
        @self.client.instrument(kind="tool")
        async def branch():
            await asyncio.sleep(0)
            with self.client.span("leaf"):
                pass

        async def trace():
            with self.client.trace("parallel"):
                await asyncio.gather(branch(), branch())

        asyncio.run(trace())
        spans = self.client.queue[0]["spans"]
        self.assertEqual(
            {i["parent"] for i in spans if i["name"] == "leaf"},
            {i["uid"] for i in spans if i["name"] == "branch"},
        )
        self.assertIsNone(self.client.context.get())

    def test_errors_redaction_and_flush(self):
        with self.assertRaises(KeyError), self.client.trace("outer"):
            with self.client.span("bad", input="private", attributes={"api_key": "secret"}):
                raise KeyError("secret")
        span = self.client.queue[0]["spans"][0]
        self.assertNotIn("input", span)
        self.assertEqual(span["attributes"]["api_key"], "[redacted]")
        self.assertEqual(span["error"], "KeyError")
        self.client._send = Mock(side_effect=OSError)
        self.assertFalse(self.client.flush())
        self.assertEqual(len(self.client.queue), 1)
        self.client._send = Mock()
        self.assertTrue(self.client.shutdown())
        self.assertFalse(self.client.queue)

    def test_automatic_batch_and_retry(self):
        client = AgentLens("local", batch_size=2, retries=1)
        client._send = Mock(side_effect=[OSError(), None])

        @client.instrument()
        def work():
            return 7

        self.assertEqual(work(), 7)
        work()
        self.assertEqual(client._send.call_count, 2)
        self.assertEqual(len(client._send.call_args.args[0]), 2)
