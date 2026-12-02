"""Integration test for Agency Agents adapter - role enforcement at execution boundaries.

Verifies that role permissions are enforced through the execute_task interface,
including:
- Role assignment and retrieval
- Permission checking (allowed/denied)
- Prohibited action checking
- can_declare_settlement always returns False (no agent can declare settlement)
- Tenant scoping
"""

from __future__ import annotations

import json
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import sys
import importlib.util

# Load AgencyAgentsAdapter from its file path
paths = {
    "agency_agents": "recovery-agent/adapters/agency-agents/adapter.py",
}
class_names = {"agency_agents": "AgencyAgentsAdapter"}
path = Path(__file__).resolve().parents[1] / paths["agency_agents"]
spec = importlib.util.spec_from_file_location("adapter_agency_agents", path)
module = importlib.util.module_from_spec(spec)
sys.modules["adapter_agency_agents"] = module
spec.loader.exec_module(module)
AgencyAgentsAdapter = getattr(module, class_names["agency_agents"])


def test_agency_agents_role_enforcement():
    """Test AgencyAgentsAdapter role enforcement through execute_task."""
    adapter = AgencyAgentsAdapter(api_base_url="", api_key="")

    # Test 1: List roles
    result = adapter.execute_task("list_roles", {})
    assert result["status"] == "COMPLETED"
    roles = result["result"]["roles"]
    role_names = {r["role"] for r in roles}
    assert "owner" in role_names
    assert "collection_manager" in role_names
    assert "recovery_employee" in role_names
    assert "observer" in role_names
    assert "auditor" in role_names
    assert "infrastructure_operator" in role_names

    # Test 2: Get role details
    result = adapter.execute_task("get_role", {"role": "owner"})
    assert result["status"] == "COMPLETED"
    assert result["result"]["role"] == "owner"
    assert "tenant.read" in result["result"]["permissions"]
    assert "checkout.write" in result["result"]["permissions"]
    assert "initiate_payments" in result["result"]["prohibited_actions"]
    assert "declare_settlement" in result["result"]["prohibited_actions"]

    # Test 3: Assign role and get agent role
    result = adapter.execute_task("assign_role", {"agent_id": "agent-001", "role": "owner"})
    assert result["status"] == "COMPLETED"
    assert result["result"]["assigned"] is True

    result = adapter.execute_task("get_agent_role", {"agent_id": "agent-001"})
    assert result["status"] == "COMPLETED"
    assert result["result"]["role"] == "owner"

    # Test 4: Check permission - owner has tenant.read
    result = adapter.execute_task("check_permission", {
        "agent_id": "agent-001",
        "permission": "tenant.read",
    })
    assert result["status"] == "COMPLETED"
    assert result["result"]["allowed"] is True

    # Test 5: Check permission - owner does NOT have observe_only (not a real permission)
    result = adapter.execute_task("check_permission", {
        "agent_id": "agent-001",
        "permission": "nonexistent.permission",
    })
    assert result["status"] == "COMPLETED"
    assert result["result"]["allowed"] is False

    # Test 6: Check prohibited - owner cannot initiate_payments
    result = adapter.execute_task("check_prohibited", {
        "agent_id": "agent-001",
        "action": "initiate_payments",
    })
    assert result["status"] == "COMPLETED"
    assert result["result"]["prohibited"] is True

    # Test 7: Check prohibited - owner cannot declare_settlement
    result = adapter.execute_task("check_prohibited", {
        "agent_id": "agent-001",
        "action": "declare_settlement",
    })
    assert result["status"] == "COMPLETED"
    assert result["result"]["prohibited"] is True

    # Test 8: can_declare_settlement always returns False (no agent can declare settlement)
    result = adapter.execute_task("can_declare_settlement", {"agent_id": "agent-001"})
    assert result["status"] == "COMPLETED"
    assert result["result"]["can_declare_settlement"] is False

    # Test 9: is_tenant_scoped - owner is tenant scoped
    result = adapter.execute_task("is_tenant_scoped", {"agent_id": "agent-001"})
    assert result["status"] == "COMPLETED"
    assert result["result"]["tenant_scoped"] is True

    # Test 10: Unknown task type
    result = adapter.execute_task("unknown_task", {})
    assert result["status"] == "FAILED"
    assert "Unknown task type" in result["error_message"]

    # Test 11: Status check
    status = adapter.status()
    assert status["framework"] == "agency-agents"
    assert status["roles_defined"] == 6

    print("Agency Agents integration test PASSED - role enforcement verified at execution boundary")
    assert True


if __name__ == "__main__":
    test_agency_agents_role_enforcement()
