"""Authenticated inbox notifications, one PostgreSQL listener per loop."""

import asyncio
from collections import defaultdict
from contextlib import asynccontextmanager, suppress

import psycopg
from sqlalchemy.exc import ArgumentError

from data.database.runtime import database_url


class Changes(asyncio.Event):
    """Bounded set of hints, even for a slow or suspended subscriber."""

    def __init__(self):
        super().__init__()
        self.pending: set[str] = set()

    def signal(self, kind: str) -> None:
        if kind in {"sync", "tables", "access"}:
            self.pending.add(kind)
            self.set()

    def take(self) -> set[str]:
        self.clear()
        pending, self.pending = self.pending, set()
        return pending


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
                    user, _, kind = notification.payload.partition("|")
                    for changed in self.subscribers.get(user, ()):
                        changed.signal(kind or "sync")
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
    changed = Changes()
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
