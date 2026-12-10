"""Fan out committed PostgreSQL calendar revisions to online devices."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from threading import Event

import psycopg
from psycopg import sql
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.postgres_pool import shared_connection
from app.mapper.postgres_calendar_revision import CHANNEL, calendar_revision, ensure_calendar_revision_schema


logger = logging.getLogger(__name__)
HEARTBEAT_SECONDS = 20
STREAM_SECONDS = 300


class CalendarChangeService:
    """One PostgreSQL listener per worker, with at most one pending update per device."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.schema_ready = False
        self.listening = False
        self._stop = Event()
        self._subscriptions: dict[str, set[asyncio.Queue[int | None]]] = {}

    async def run(self) -> None:
        """Keep the database listener alive independently of HTTP requests."""
        loop = asyncio.get_running_loop()
        await asyncio.to_thread(self._listen, loop)

    def stop(self) -> None:
        self._stop.set()

    def _listen(self, loop: asyncio.AbstractEventLoop) -> None:
        # psycopg's synchronous wait also works under Windows I/O completion event loops.
        retry = 1
        while not self._stop.is_set():
            try:
                if not self.schema_ready:
                    ensure_calendar_revision_schema(self.settings)
                    loop.call_soon_threadsafe(setattr, self, "schema_ready", True)
                with psycopg.connect(self.settings.postgres_dsn, autocommit=True,
                                     keepalives_idle=20, keepalives_interval=5, keepalives_count=3) as db:
                    db.execute(sql.SQL("LISTEN {}").format(sql.Identifier(CHANNEL)))
                    loop.call_soon_threadsafe(setattr, self, "listening", True)
                    retry = 1
                    logger.info("Calendar revision listener connected")
                    while not self._stop.is_set():
                        # Timeout allows bounded shutdown even without incoming notifications.
                        for notification in db.notifies(timeout=1):
                            self._dispatch_notification(loop, notification.payload)
                            if self._stop.is_set():
                                return
            except psycopg.Error as exc:
                logger.warning("Calendar revision listener unavailable: %s", type(exc).__name__)
            finally:
                loop.call_soon_threadsafe(self._listener_closed)
            self._stop.wait(retry)
            retry = min(retry * 2, 30)

    def _dispatch_notification(self, loop: asyncio.AbstractEventLoop, payload: str) -> None:
        try:
            owner, revision = json.loads(payload)
            if not isinstance(owner, str) or type(revision) is not int or revision < 1:
                return
        except (TypeError, ValueError):
            return
        loop.call_soon_threadsafe(self._publish, owner, revision)

    @staticmethod
    def _offer(queue: asyncio.Queue[int | None], revision: int | None) -> None:
        if queue.full():
            pending = queue.get_nowait()
            if revision is not None:
                revision = None if pending is None else max(pending, revision)
        queue.put_nowait(revision)

    def _publish(self, owner_id: str, revision: int) -> None:
        for queue in self._subscriptions.get(owner_id, ()):
            self._offer(queue, revision)

    def _listener_closed(self) -> None:
        self.listening = False
        for queues in self._subscriptions.values():
            for queue in queues:
                self._offer(queue, None)

    def version(self, owner_id: str) -> int:
        return calendar_revision(self.settings, owner_id)

    async def events(self, owner_id: str) -> AsyncIterator[str]:
        """Subscribe before reading the durable revision so the first update cannot be lost."""
        if not self.listening:
            return
        queue: asyncio.Queue[int | None] = asyncio.Queue(maxsize=1)
        self._subscriptions.setdefault(owner_id, set()).add(queue)
        try:
            # Request middleware may release its connection as soon as headers are sent.
            token = shared_connection.set(None)
            try:
                latest = await run_in_threadpool(self.version, owner_id)
            finally:
                shared_connection.reset(token)
            yield "retry: 2000\n\n"
            yield _calendar_event(latest)
            loop = asyncio.get_running_loop()
            deadline = loop.time() + STREAM_SECONDS
            while (remaining := deadline - loop.time()) > 0:
                try:
                    revision = await asyncio.wait_for(queue.get(), min(HEARTBEAT_SECONDS, remaining))
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                if revision is None:
                    return
                if revision > latest:
                    latest = revision
                    yield _calendar_event(latest)
        except psycopg.OperationalError as exc:
            logger.warning("Could not read calendar revision for stream: %s", type(exc).__name__)
        finally:
            queues = self._subscriptions[owner_id]
            queues.discard(queue)
            if not queues:
                del self._subscriptions[owner_id]


def _calendar_event(revision: int) -> str:
    return f'event: calendar\nid: {revision}\ndata: {{"revision":"{revision}"}}\n\n'
