"""Translate private inbox and table change signals into short-lived SSE responses."""

import asyncio


async def inbox_events(user_id: str, subscribe):
    # Reconnect within the function's lifetime for a fresh auth check. No identity,
    # code or invitation is streamed. Every read uses the normal protected API.
    async with subscribe(user_id) as (hub, changed):
        if hub.closed:
            yield "retry: 30000\n\n"
            return
        yield "retry: 2000\ndata: sync\n\ndata: ready\n\n"
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 50
        while (remaining := deadline - loop.time()) > 0:
            try:
                await asyncio.wait_for(changed.wait(), min(remaining, 12))
            except TimeoutError:
                yield ": keepalive\n\n"
                continue
            if hub.closed:
                yield "retry: 30000\n\n"
                return
            pending = changed.take()
            if "sync" in pending:
                yield "data: sync\n\n"
            if "access" in pending:
                yield "data: access\n\n"
            elif "tables" in pending:
                yield "data: tables\n\n"
