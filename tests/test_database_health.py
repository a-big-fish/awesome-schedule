from time import sleep

from app.core.database_health import DatabaseHealthMonitor

DSN = "postgresql://user:secret@db.example:5432/interview-system"


def test_health_probe_tracks_staleness_recovers_and_resets_pools():
    state = {"ok": False, "recovered": 0}

    def probe():
        if not state["ok"]:
            raise RuntimeError("offline")

    monitor = DatabaseHealthMonitor(
        DSN, stale_after=0.08, probe=probe,
        on_recover=lambda: state.__setitem__("recovered", state["recovered"] + 1),
    )
    assert not monitor.healthy
    assert monitor.check_now() is False
    state["ok"] = True
    assert monitor.check_now() is True
    assert monitor.healthy and state["recovered"] == 1
    sleep(0.1)
    assert not monitor.healthy
    assert monitor.check_now() is True
    assert monitor.healthy and state["recovered"] == 2


def test_health_monitor_waits_for_initial_probe_and_stops():
    state = {"ok": False}

    def probe():
        if not state["ok"]:
            raise RuntimeError("offline")

    monitor = DatabaseHealthMonitor(DSN, interval=0.02, stale_after=0.2, probe=probe)
    monitor.start()
    try:
        assert monitor.wait_ready(0.1) is False
        state["ok"] = True
        assert monitor.wait_ready(1.0) is True
    finally:
        monitor.stop()
    assert monitor._thread is None
