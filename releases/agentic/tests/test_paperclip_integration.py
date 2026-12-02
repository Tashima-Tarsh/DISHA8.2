"""Integration test for Paperclip adapter against a local mock upstream.

Starts a local HTTP server mimicking the Paperclip API, then verifies the
PaperclipAdapter can fetch companies, fetch employees, and create collection
tasks through real HTTP communication.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import sys
import importlib.util

# Load PaperclipAdapter from its file path
paths = {
    "paperclip": "recovery-agent/adapters/paperclip/adapter/paperclip_adapter.py",
}
class_names = {"paperclip": "PaperclipAdapter"}
path = Path(__file__).resolve().parents[1] / paths["paperclip"]
spec = importlib.util.spec_from_file_location("adapter_paperclip", path)
module = importlib.util.module_from_spec(spec)
sys.modules["adapter_paperclip"] = module
spec.loader.exec_module(module)
PaperclipAdapter = getattr(module, class_names["paperclip"])


class PaperclipMockHandler(BaseHTTPRequestHandler):
    """Mock Paperclip API server."""

    def do_GET(self):
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
        elif self.path == "/api/v1/companies":
            self._send_json(200, [
                {
                    "id": "company-001",
                    "name": "Merchant Corp",
                    "owner_id": "owner-001",
                    "created_at": "2026-01-15T00:00:00Z",
                },
                {
                    "id": "company-002",
                    "name": "Retail Holdings",
                    "owner_id": "owner-002",
                    "created_at": "2026-02-20T00:00:00Z",
                },
            ])
        elif self.path.startswith("/api/v1/companies/") and self.path.endswith("/employees"):
            self._send_json(200, [
                {
                    "id": "employee-001",
                    "company_id": "company-001",
                    "name": "Alice Recovery Agent",
                    "email": "alice@merchant.example.com",
                    "role": "recovery_employee",
                    "assigned_device_id": "device-001",
                    "assigned_receiver_upi": "alice@upi.example.in",
                    "is_active": True,
                },
                {
                    "id": "employee-002",
                    "company_id": "company-001",
                    "name": "Bob Recovery Agent",
                    "email": "bob@merchant.example.com",
                    "role": "recovery_employee",
                    "assigned_device_id": "device-002",
                    "assigned_receiver_upi": "bob@upi.example.in",
                    "is_active": True,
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


def run_paperclip_mock():
    server = HTTPServer(("127.0.0.1", 18081), PaperclipMockHandler)
    server.serve_forever()


def test_paperclip_integration():
    """Test PaperclipAdapter against local mock upstream."""
    # Start mock server in background thread
    server_thread = threading.Thread(target=run_paperclip_mock, daemon=True)
    server_thread.start()
    time.sleep(0.5)  # Allow server to start

    try:
        # Create adapter pointing to local mock
        adapter = PaperclipAdapter(
            api_base_url="http://127.0.0.1:18081",
            api_key="test-key-123",
        )

        # Test 1: fetch_companies
        companies = adapter.fetch_companies()
        assert len(companies) == 2, f"Expected 2 companies, got {len(companies)}"
        assert companies[0].company_id == "company-001"
        assert companies[0].name == "Merchant Corp"
        assert companies[0].owner_id == "owner-001"

        # Test 2: fetch_employees
        employees = adapter.fetch_employees("company-001")
        assert len(employees) == 2, f"Expected 2 employees, got {len(employees)}"
        assert employees[0].employee_id == "employee-001"
        assert employees[0].name == "Alice Recovery Agent"
        assert employees[0].assigned_receiver_upi == "alice@upi.example.in"

        # Test 3: create_collection_task
        result = adapter.create_collection_task("company-001", "service-001", 10000)
        assert result["tenant_id"] == "company-001"
        assert result["service_id"] == "service-001"
        assert result["amount_paise"] == 10000
        assert result["role"] == "collection_employee"
        assert result["can_declare_settlement"] is False

        # Test 4: map_company_to_tenant
        company = companies[0]
        tenant = adapter.map_company_to_tenant(company)
        assert tenant["id"] == "company-001"
        assert tenant["name"] == "Merchant Corp"
        assert tenant["owner_id"] == "owner-001"

        # Test 5: map_employee_to_recovery_employee
        employee = employees[0]
        recovery_employee = adapter.map_employee_to_recovery_employee(employee)
        assert recovery_employee["id"] == "employee-001"
        assert recovery_employee["tenant_id"] == "company-001"
        assert recovery_employee["name"] == "Alice Recovery Agent"
        assert recovery_employee["assigned_receiver_upi"] == "alice@upi.example.in"

        # Test 6: execute_task - fetch_companies
        result = adapter.execute_task("fetch_companies", {})
        assert result["status"] == "COMPLETED"
        assert len(result["result"]["companies"]) == 2

        # Test 7: execute_task - fetch_employees
        result = adapter.execute_task("fetch_employees", {"company_id": "company-001"})
        assert result["status"] == "COMPLETED"
        assert len(result["result"]["employees"]) == 2

        # Test 8: execute_task - create_collection_task
        result = adapter.execute_task("create_collection_task", {
            "merchant_id": "company-001",
            "service_id": "service-001",
            "amount_paise": 5000,
        })
        assert result["status"] == "COMPLETED"
        assert result["result"]["amount_paise"] == 5000

        # Test 9: execute_task - unknown task type
        result = adapter.execute_task("unknown_task", {})
        assert result["status"] == "FAILED"
        assert "Unknown task type" in result["error_message"]

        # Test 10: status
        status = adapter.status()
        assert status["framework"] == "paperclip"
        assert status["configured"] is True
        assert status["reachable"] is True
        assert status["mode"] == "http_adapter"

        print("Paperclip integration test PASSED - all operations successful against real HTTP upstream")
        assert True

    finally:
        pass  # Server thread is daemon, will exit with main process


if __name__ == "__main__":
    test_paperclip_integration()
