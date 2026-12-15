"""Active availability gate for the metadata PostgreSQL endpoint.

A stale pooled connection can block inside psycopg's acquisition-time check for
longer than the pool timeout during a network outage. A small independent probe
detects that state and lets request paths fail fast instead of waiting for the
operating system's TCP timeout. Recovery resets the pools so stale connections
are not reused.
"""

from threading import Event, Lock, Thread
from time import monotonic, sleep

import psycopg
from psycopg.conninfo import make_conninfo


class DatabaseHealthMonitor:
    """Probe one PostgreSQL endpoint and expose a recent-success health signal."""

    def __init__(
        self,
        conninfo: str,
        *,
        interval: float = 1.5,
        stale_after: float = 4.0,
        connect_timeout: float = 2.0,
        statement_timeout_ms: int = 2_000,
        on_recover=None,
        probe=None,
    ) -> None:
        self.conninfo = conninfo
        self.interval = interval
        self.stale_after = stale_after
        self.on_recover = on_recover
        self.probe_dsn = make_conninfo(
            conninfo,
            connect_timeout=connect_timeout,
            options=f"-c statement_timeout={statement_timeout_ms}",
        )
        self._probe = probe or self._probe_database
        self._last_ok: float | None = None
        self._lock = Lock()
        self._stop = Event()
        self._thread: Thread | None = None

    def applies(self, conninfo: str) -> bool:
        """Only gate the endpoint this monitor was configured for."""
        return conninfo == self.conninfo

    @property
    def healthy(self) -> bool:
        with self._lock:
            return self._last_ok is not None and monotonic() - self._last_ok <= self.stale_after

    def _probe_database(self) -> None:
        with psycopg.connect(self.probe_dsn, autocommit=True) as connection:
            connection.execute("SELECT 1").fetchone()

    def check_now(self) -> bool:
        """Run one probe synchronously; used by tests and the background loop."""
        try:
            self._probe()
        except Exception:  # noqa: BLE001 - any probe failure means unavailable
            return False
        was_healthy = self.healthy
        if not was_healthy and self.on_recover is not None:
            try:
                self.on_recover()
            except Exception:  # noqa: BLE001 - pool reset is best effort
                pass
        with self._lock:
            self._last_ok = monotonic()
        return True

    def _run(self) -> None:
        while not self._stop.is_set():
            ok = self.check_now()
            self._stop.wait(self.interval if ok else 0.5)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = Thread(target=self._run, name="database-health", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None

    def wait_ready(self, timeout: float = 2.5) -> bool:
        deadline = monotonic() + timeout
        while monotonic() < deadline:
            if self.healthy:
                return True
            sleep(0.05)
        return self.healthy
