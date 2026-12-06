from datetime import datetime, timedelta, timezone

from app.services.dashboard import LINE_TAGS, derive_line_status, progress_pct

NOW = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)


def test_line_status_fresh_values():
    fresh = NOW - timedelta(seconds=5)
    latest = {tag: (0.0, fresh) for tag in LINE_TAGS}
    latest["on_maquina_bolsas"] = (1.0, fresh)
    latest["nEstado"] = (1.0, fresh)
    latest["count_bolsas"] = (120.0, fresh)
    status = derive_line_status(latest, NOW)
    assert status.bags_machine == "ON"
    assert status.cups_machine == "OFF"
    assert status.robot_state == 1
    assert status.robot_state_label == "Operando"
    assert status.stale is False
    assert status.counters["count_bolsas"] == 120.0
    assert len(status.tags) == len(LINE_TAGS)


def test_line_status_stale_and_missing():
    old = NOW - timedelta(seconds=120)
    status = derive_line_status({"nEstado": (2.0, old)}, NOW)
    assert status.robot_state_label == "Parado"
    assert status.bags_machine == "SIN_DATOS"
    assert status.stale is True
    assert all(t.stale for t in status.tags)


def test_line_status_no_data():
    status = derive_line_status({}, NOW)
    assert status.robot_state is None
    assert status.robot_state_label == "Sin datos"
    assert status.last_update is None


def test_progress_pct():
    assert progress_pct(1539, 3078) == 50.0
    assert progress_pct(None, 3078) == 0.0
    assert progress_pct(10, 0) is None
