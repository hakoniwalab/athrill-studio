"""Regression tests for smoke WebSocket deadlines (no firmware required)."""

import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import aiohttp

from smoke_ws import messages_until


class WebSocketDeadlineTests(unittest.IsolatedAsyncioTestCase):
    async def test_silent_socket_times_out_and_cancels_receive(self):
        ws = AsyncMock()
        cancelled = asyncio.Event()

        async def silent_receive():
            try:
                await asyncio.Future()
            finally:
                cancelled.set()

        ws.receive.side_effect = silent_receive
        failures = []
        received = [
            msg async for msg in messages_until(ws, 0.05, failures, "timed out")
        ]
        self.assertEqual(received, [])
        self.assertEqual(failures, ["timed out"])
        self.assertTrue(cancelled.is_set())

    async def test_deadline_is_not_reset_by_messages(self):
        ws = AsyncMock()
        message = aiohttp.WSMessage(aiohttp.WSMsgType.TEXT, "{}", "")
        ws.receive.return_value = message
        failures = []
        with patch("smoke_ws.monotonic", side_effect=[0.0, 0.1, 0.8, 1.1]):
            received = [
                msg async for msg in messages_until(ws, 1, failures, "timed out")
            ]
        self.assertEqual(received, [message, message])
        self.assertEqual(ws.receive.await_count, 2)
        self.assertEqual(failures, ["timed out"])

    async def test_early_close_fails(self):
        for kind in (
            aiohttp.WSMsgType.CLOSE,
            aiohttp.WSMsgType.CLOSING,
            aiohttp.WSMsgType.CLOSED,
        ):
            with self.subTest(kind=kind):
                ws = AsyncMock()
                ws.receive.return_value = aiohttp.WSMessage(kind, None, None)
                failures = []
                received = [
                    msg async for msg in messages_until(ws, 1, failures, "timed out")
                ]
                self.assertEqual(received, [])
                self.assertEqual(
                    failures, ["the WebSocket closed before the run completed"]
                )

    async def test_websocket_error_fails(self):
        ws = AsyncMock()
        ws.receive.return_value = aiohttp.WSMessage(
            aiohttp.WSMsgType.ERROR, RuntimeError("broken socket"), None
        )
        failures = []
        received = [
            msg async for msg in messages_until(ws, 1, failures, "timed out")
        ]
        self.assertEqual(received, [])
        self.assertEqual(failures, ["WebSocket error: broken socket"])

    async def test_non_text_is_skipped_and_caller_can_complete(self):
        ws = AsyncMock()
        ws.receive.side_effect = [
            aiohttp.WSMessage(aiohttp.WSMsgType.PING, b"", ""),
            aiohttp.WSMessage(aiohttp.WSMsgType.TEXT, '{"state":"exited"}', ""),
        ]
        failures = []
        async for msg in messages_until(ws, 1, failures, "timed out"):
            self.assertEqual(msg.json(), {"state": "exited"})
            break
        self.assertEqual(ws.receive.await_count, 2)
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
