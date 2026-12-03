"""Bound WebSocket message collection by one wall-clock deadline."""

from __future__ import annotations

import asyncio
from time import monotonic

import aiohttp


async def messages_until(ws, seconds: float, failures: list[str], timeout_message: str):
    """Yield text messages until the caller finishes or the stream fails.

    A single monotonic deadline covers all receives, including aiohttp's
    internally handled heartbeat frames. A close before the caller has
    observed completion is a test failure, not a successful end of iteration.
    """
    deadline = monotonic() + seconds
    while True:
        remaining = deadline - monotonic()
        if remaining <= 0:
            failures.append(timeout_message)
            return
        try:
            msg = await asyncio.wait_for(ws.receive(), remaining)
        except asyncio.TimeoutError:
            failures.append(timeout_message)
            return
        if msg.type in (
            aiohttp.WSMsgType.CLOSE,
            aiohttp.WSMsgType.CLOSING,
            aiohttp.WSMsgType.CLOSED,
        ):
            failures.append("the WebSocket closed before the run completed")
            return
        if msg.type == aiohttp.WSMsgType.ERROR:
            failures.append(f"WebSocket error: {msg.data}")
            return
        if msg.type == aiohttp.WSMsgType.TEXT:
            yield msg
