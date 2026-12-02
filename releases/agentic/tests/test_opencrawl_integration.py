"""Integration test for OpenClaw adapter against a local mock upstream.

Starts a local HTTP server mimicking the OpenClaw API, then verifies the
OpenClawAdapter can fetch agents, fetch skills, and list restricted skills
through real HTTP communication.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import sys
import importlib.util

# Load OpenClawAdapter from its file path
paths = {
    "openclaw": "recovery-agent/adapters/openclaw/adapter/openclaw_adapter.py",
}
class_names = {"openclaw": "OpenClawAdapter"}
path = Path(__file__).resolve().parents[1] / paths["openclaw"]
spec = importlib.util.spec_from_file_location("adapter_openclaw", path)
module = importlib.util.module_from_spec(spec)
sys.modules["adapter_openclaw"] = module
spec.loader.exec_module(module)
OpenClawAdapter = getattr(module, class_names["openclaw"])


class OpenClawMockHandler(BaseHTTPRequestHandler):
    """Mock OpenClaw API server."""

    def do_GET(self):
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
        elif self.path == "/api/v1/agents":
            self._send_json(200, [
                {
                    "id": "agent-001",
                    "device_id": "dev-001",
                    "status": "active",
                    "capabilities": ["notification_observation", "evidence_extraction"],
                    "last_heartbeat": "2026-12-02T01:00:00Z",
                },
                {
                    "id": "agent-002",
                    "device_id": "dev-002",
                    "status": "idle",
                    "capabilities": ["evidence_correlation"],
                    "last_heartbeat": "2026-12-02T00:55:00Z",
                },
            ])
        elif self.path == "/api/v1/skills":
            self._send_json(200, [
                {
                    "id": "skill-001",
                    "name": "Notification Observation",
                    "version": "1.0.0",
                    "description": "Observe payment notifications from Android devices",
                },
                {
                    "id": "skill-002",
                    "name": "Evidence Extraction",
                    "version": "2.0.0",
                    "description": "Extract structured transaction observations",
                },
            ])
        else:
            self._send_json(404, {"error": "Not found"})

    def _send_json(self, code: int, data: dict):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass  # Suppress log output


def run_openclaw_mock():
    server = HTTPServer(("127.0.0.1", 18080), OpenClawMockHandler)
    server.serve_forever()


def test_openclaw_integration():
    """Test OpenClawAdapter against local mock upstream."""
    # Start mock server in background thread
    server_thread = threading.Thread(target=run_openclaw_mock, daemon=True)
    server_thread.start()
    time.sleep(0.5)  # Allow server to start

    try:
        # Create adapter pointing to local mock
        adapter = OpenClawAdapter(
            api_base_url="http://127.0.0.1:18080",
            api_key="test-key-123",
        )

        # Test 1: fetch_agents
        agents = adapter.fetch_agents()
        assert len(agents) == 2, f"Expected 2 agents, got {len(agents)}"
        assert agents[0].agent_id == "agent-001"
        assert agents[0].device_id == "dev-001"
        assert agents[0].status == "active"
        assert "notification_observation" in agents[0].capabilities

        # Test 2: fetch_skills
        skills = adapter.fetch_skills()
        assert len(skills) == 2, f"Expected 2 skills, got {len(skills)}"
        assert skills[0].skill_id == "skill-001"
        assert skills[0].name == "Notification Observation"

        # Test 3: restricted_skills
        restricted = adapter.restricted_skills()
        assert "notification_observation" in restricted
        assert "evidence_extraction" in restricted
        assert "evidence_correlation" in restricted
        assert "exception_review" in restricted
        assert "operational_reporting" in restricted

        # Test 4: execute_task - fetch_agents
        result = adapter.execute_task("fetch_agents", {})
        assert result["status"] == "COMPLETED"
        assert len(result["result"]["agents"]) == 2

        # Test 5: execute_task - fetch_skills
        result = adapter.execute_task("fetch_skills", {})
        assert result["status"] == "COMPLETED"
        assert len(result["result"]["skills"]) == 2

        # Test 6: execute_task - restricted_skills
        result = adapter.execute_task("restricted_skills", {})
        assert result["status"] == "COMPLETED"
        assert "notification_observation" in result["result"]["restricted_skills"]

        # Test 7: execute_task - unknown task type
        result = adapter.execute_task("unknown_task", {})
        assert result["status"] == "FAILED"
        assert "Unknown task type" in result["error_message"]

        # Test 8: status
        status = adapter.status()
        assert status["framework"] == "openclaw"
        assert status["configured"] is True
        assert status["reachable"] is True
        assert status["mode"] == "http_adapter"

        print("OpenClaw integration test PASSED - all operations successful against real HTTP upstream")
        assert True

    finally:
        pass  # Server thread is daemon, will exit with main process


if __name__ == "__main__":
    test_openclaw_integration()
