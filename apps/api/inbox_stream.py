"""Short-lived authenticated SSE subscriptions, one PostgreSQL listener per loop."""

import asyncio
from collections import defaultdict
from contextlib import asynccontextmanager, suppress

import psycopg
from sqlalchemy.exc import ArgumentError

from core import database_url


class InboxHub:
    def __init__(self):
        self.subscribers = defaultdict(set)
        self.ready = asyncio.Event()
        self.closed = False
        self.task = asyncio.create_task(self.listen())

    async def listen(self):
        try:
            # LISTEN needs a session connection and won't work via transaction pooling.
            uri = database_url(direct=True).set(drivername="postgresql")
            async with await psycopg.AsyncConnection.connect(
                uri.render_as_string(hide_password=False),
                application_name="fortunebite-inbox",
                connect_timeout=4,
                autocommit=True,
            ) as conn:
                await conn.execute("LISTEN fortunebite_inbox")
                self.ready.set()
                async for notification in conn.notifies():
                    for changed in self.subscribers.get(notification.payload, ()):
                        changed.set()
        except (
            psycopg.Error,
            KeyError,
            ValueError,
            RuntimeError,
            ArgumentError,
            OSError,
        ):
            # Polling remains available when the direct connection is unavailable.
            pass
        finally:
            self.closed = True
            self.ready.set()
            for listeners in self.subscribers.values():
                for changed in listeners:
                    changed.set()


_hubs: dict[asyncio.AbstractEventLoop, InboxHub] = {}


@asynccontextmanager
async def subscribe(user_id: str):
    loop = asyncio.get_running_loop()
    hub = _hubs.get(loop)
    if hub is None or hub.closed:
        hub = _hubs[loop] = InboxHub()
    changed = asyncio.Event()
    listeners = hub.subscribers[user_id]
    listeners.add(changed)
    try:
        await hub.ready.wait()
        yield hub, changed
    finally:
        listeners.discard(changed)
        if not listeners:
            del hub.subscribers[user_id]
        if not hub.subscribers:
            if _hubs.get(loop) is hub:
                del _hubs[loop]
            hub.task.cancel()
            with suppress(asyncio.CancelledError):
                await hub.task


async def inbox_events(user_id: str):
    # Reconnect within the function's lifetime for a fresh auth check. No identity,
    # code or invitation is streamed. Every read uses the normal protected inbox.
    async with subscribe(user_id) as (hub, changed):
        if hub.closed:
            yield "retry: 30000\n\n"
            return
        yield "retry: 2000\ndata: sync\n\n"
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
            changed.clear()
            yield "data: sync\n\n"
