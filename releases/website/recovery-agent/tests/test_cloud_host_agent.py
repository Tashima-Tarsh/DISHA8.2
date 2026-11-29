"""Unit tests for Cloud Android Workspace Host Agent."""

import sys
from pathlib import Path
import subprocess
import pytest
from fastapi.testclient import TestClient

# Ensure recovery-agent directory is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cloud_host_agent import app, manager, SENSITIVE_FOCUS_PATTERNS, InputCommand


@pytest.fixture(autouse=True)
def mock_adb(monkeypatch):
    """Mock ADB runner to simulate Android device responses without physical device."""
    def fake_run_adb(*args, timeout=10.0):
        cmd = " ".join(args)
        if "getprop sys.boot_completed" in cmd:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="1\n", stderr="")
        if "dumpsys battery" in cmd:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="Current Battery Service state:\n  level: 88\n", stderr="")
        if "df -m /data" in cmd:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="Filesystem 1M-blocks Used Available Use% Mounted on\n/dev/block/dm-0 12000 4000 8000 34% /data\n", stderr="")
        if "dumpsys window windows" in cmd:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="  mCurrentFocus=Window{1a2b3c u0 com.agentic.pay.connectivitytest/MainActivity}\n", stderr="")
        if "pm path com.agentic.pay.connectivitytest" in cmd:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="package:/data/app/com.agentic.pay.connectivitytest-1/base.apk\n", stderr="")
        if "dumpsys activity services com.agentic.pay.connectivitytest" in cmd:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="  * ServiceRecord{1234 com.agentic.pay.connectivitytest/.WorkerService}\n", stderr="")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="Success\n", stderr="")

    monkeypatch.setattr(manager, "run_adb", fake_run_adb)
    monkeypatch.setattr(manager, "is_connected", lambda: True)
    monkeypatch.setattr(manager, "is_boot_completed", lambda: True)
    monkeypatch.setattr(manager, "is_observer_installed", lambda: True)
    monkeypatch.setattr(manager, "is_observer_running", lambda: True)


def test_healthz_healthy():
    with TestClient(app) as client:
        res = client.get("/healthz")
        assert res.status_code == 200
        data = res.json()
        assert data["ok"] is True
        assert data["connected"] is True
        assert data["boot_completed"] is True
        assert "device_id" in data


def test_healthz_unhealthy(monkeypatch):
    monkeypatch.setattr(manager, "is_connected", lambda: False)
    with TestClient(app) as client:
        res = client.get("/healthz")
        assert res.status_code == 503
        data = res.json()
        assert data["ok"] is False


def test_get_status():
    with TestClient(app) as client:
        res = client.get("/android/status")
        assert res.status_code == 200
        data = res.json()
        assert data["connected"] is True
        assert data["state"] == "BOOTED"
        assert data["battery_level"] == 88
        assert data["storage_free_mb"] == 8000
        assert data["sensitive_redacted"] is False
        assert data["observer_installed"] is True
        assert data["observer_running"] is True


def test_sensitive_screen_redaction(monkeypatch):
    """When a PIN or password screen is focused, sensitive_redacted must be True."""
    def fake_run_sensitive(*args, timeout=10.0):
        if "dumpsys window windows" in " ".join(args):
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="  mCurrentFocus=Window{999 u0 com.upi.bank/EnterUpiPinActivity}\n", stderr="")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="Success\n", stderr="")

    monkeypatch.setattr(manager, "run_adb", fake_run_sensitive)
    status = manager.get_device_status()
    assert status["sensitive_redacted"] is True
    assert manager.is_sensitive_focused is True

    # Screenshot endpoint must shield/redact
    with TestClient(app) as client:
        res = client.get("/android/screenshot")
        assert res.status_code == 200
        assert res.json()["redacted"] is True
        assert res.json()["data"] is None


def test_input_injection_tap():
    with TestClient(app) as client:
        res = client.post("/android/input", json={"action": "tap", "x": 500, "y": 800})
        assert res.status_code == 200
        assert res.json()["ok"] is True


def test_input_injection_navigation():
    with TestClient(app) as client:
        for action in ["back", "home", "recent", "power"]:
            res = client.post("/android/input", json={"action": action})
            assert res.status_code == 200
            assert res.json()["ok"] is True


def test_ensure_observer():
    with TestClient(app) as client:
        res = client.post("/android/observer/ensure")
        assert res.status_code == 200
        assert res.json()["ok"] is True
        assert res.json()["running"] is True
