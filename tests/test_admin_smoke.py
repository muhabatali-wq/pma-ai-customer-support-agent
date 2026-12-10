from pathlib import Path

from streamlit.testing.v1 import AppTest

ADMIN_FILE = str(Path(__file__).resolve().parents[1] / "admin.py")


def test_login_screen_loads(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "test-only-password-123456")

    at = AppTest.from_file(ADMIN_FILE, default_timeout=60)
    at.run()

    assert not at.exception, [e.value for e in at.exception]
    assert len(at.text_input) >= 1


def test_dashboard_loads_when_logged_in(monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "test-only-password-123456")

    at = AppTest.from_file(ADMIN_FILE, default_timeout=60)
    at.session_state["admin_authenticated"] = True
    at.run()

    assert not at.exception, [e.value for e in at.exception]
