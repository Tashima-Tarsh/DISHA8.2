"""Agency-Agents Adapter - Role Templates and RBAC Enforcement.

Implements real role enforcement for DISHA Agentic Pay roles:
- Owner
- Collection Manager
- Recovery Employee
- Observer
- Auditor
- Infrastructure Operator

Role templates are configuration, not a running external service.
Authorization is enforced in application code independently of agent instructions.

Upstream: https://github.com/msitarzewski/agency-agents.git
Pinned SHA: 8ae6164602c95ca78828b148b9052460ee426885
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set


@dataclass
class RoleDefinition:
    """Role definition with explicit permissions, tenant scope and prohibited actions."""
    role: str
    title: str
    description: str
    permissions: Set[str] = field(default_factory=set)
    prohibited_actions: Set[str] = field(default_factory=set)
    tenant_scoped: bool = True


class AgencyAgentsAdapter:
    """Agency-Agents role template adapter.

    Implements role enforcement for DISHA's authorization model.
    Every role has explicit permissions, tenant scope and prohibited actions.
    """

    ROLES: Dict[str, RoleDefinition] = {
        "owner": RoleDefinition(
            role="owner",
            title="SuperAdmin / Merchant Owner",
            description="Full platform administration, device fleet management, and workflow routing.",
            permissions={
                "tenant.read", "tenant.write",
                "employee.read", "employee.write",
                "device.read", "device.write",
                "checkout.read", "checkout.write",
                "observation.read",
                "ledger.read", "ledger.write",
                "n8n.trigger",
                "dashboard.read", "dashboard.write",
                "adapter.configure",
                "adapter.health",
            },
            prohibited_actions={
                "initiate_payments",
                "read_customer_credentials",
                "modify_amounts",
                "declare_settlement",
            },
            tenant_scoped=True,
        ),
        "collection_manager": RoleDefinition(
            role="collection_manager",
            title="Collection Operations Manager",
            description="Supervises checkout campaigns, escalations, and employee quota distribution.",
            permissions={
                "employee.read",
                "device.read",
                "checkout.read", "checkout.write",
                "observation.read",
                "ledger.read",
                "escalate",
            },
            prohibited_actions={
                "modify_device_assignments",
                "change_amounts",
                "declare_settlement",
            },
            tenant_scoped=True,
        ),
        "recovery_employee": RoleDefinition(
            role="recovery_employee",
            title="Autonomous Recovery Digital Agent",
            description="Captures push notifications on assigned device and reports cryptographically signed observations.",
            permissions={
                "checkout.read (own)",
                "observation.write (own device)",
                "ledger.read (own employee)",
            },
            prohibited_actions={
                "modify_device_assignments",
                "view_other_employees_data",
                "declare_settlement",
            },
            tenant_scoped=True,
        ),
        "observer": RoleDefinition(
            role="observer",
            title="Authorized Observer",
            description="Observes payment notifications and evidence on authorized devices only.",
            permissions={
                "observation.read (authorized)",
                "device.read (authorized)",
            },
            prohibited_actions={
                "initiate_payments",
                "modify_any_data",
                "declare_settlement",
                "configure_workflows",
            },
            tenant_scoped=True,
        ),
        "auditor": RoleDefinition(
            role="auditor",
            title="Forensic Cryptographic Auditor",
            description="Verifies end-to-end audit log integrity, signature verification proofs, and double-entry consistency.",
            permissions={
                "audit.read",
                "observation.read (all tenants)",
                "ledger.read (all tenants)",
            },
            prohibited_actions={
                "modify_any_data",
                "initiate_payments",
                "configure_workflows",
            },
            tenant_scoped=False,
        ),
        "infrastructure_operator": RoleDefinition(
            role="infrastructure_operator",
            title="Infrastructure Operator",
            description="Operates infrastructure, monitors health, manages deployment lifecycle.",
            permissions={
                "adapter.configure",
                "adapter.health",
                "adapter.enable",
                "adapter.disable",
                "dashboard.read",
                "infrastructure.read",
            },
            prohibited_actions={
                "initiate_payments",
                "modify_amounts",
                "declare_settlement",
                "read_customer_credentials",
            },
            tenant_scoped=False,
        ),
    }

    def __init__(self, api_base_url: str = "", api_key: str = ""):
        """Initialize the Agency-Agents role enforcement adapter.

        Accepts api_base_url and api_key for interface compatibility with
        other adapters, though Agency-Agents roles are enforced locally and
        do not require upstream connectivity.
        """
        self.api_base_url = api_base_url.rstrip("/") if api_base_url else ""
        self.api_key = api_key
        self._role_assignments: dict = {}  # agent_id -> role

    def status(self) -> dict:
        """Report adapter status."""
        return {
            "framework": "agency-agents",
            "roles_defined": len(self.ROLES),
            "roles": list(self.ROLES.keys()),
            "mode": "local_enforcement",
            "upstream_cloned": False,
        }

    def get_role(self, role: str) -> Optional[RoleDefinition]:
        """Get a role definition by name."""
        return self.ROLES.get(role)

    def list_roles(self) -> List[RoleDefinition]:
        """List all role definitions."""
        return list(self.ROLES.values())

    def assign_role(self, agent_id: str, role: str) -> bool:
        """Assign a role to an agent."""
        if role not in self.ROLES:
            return False
        self._role_assignments[agent_id] = role
        return True

    def get_agent_role(self, agent_id: str) -> Optional[str]:
        """Get the role assigned to an agent."""
        return self._role_assignments.get(agent_id)

    def check_permission(self, agent_id: str, permission: str) -> bool:
        """Check if an agent has a specific permission."""
        role_name = self._role_assignments.get(agent_id)
        if role_name is None:
            return False
        role = self.ROLES.get(role_name)
        if role is None:
            return False
        return permission in role.permissions

    def check_prohibited(self, agent_id: str, action: str) -> bool:
        """Check if an action is prohibited for an agent's role."""
        role_name = self._role_assignments.get(agent_id)
        if role_name is None:
            return True  # Unknown agent - deny all
        role = self.ROLES.get(role_name)
        if role is None:
            return True
        return action in role.prohibited_actions

    def can_declare_settlement(self, agent_id: str) -> bool:
        """Agents may propose observations. Only deterministic backend logic
        may accept evidence or change collection state. No role may declare
        financial settlement."""
        return False

    def is_tenant_scoped(self, agent_id: str) -> bool:
        """Check if an agent's role is tenant-scoped."""
        role_name = self._role_assignments.get(agent_id)
        if role_name is None:
            return True
        role = self.ROLES.get(role_name)
        if role is None:
            return True
        return role.tenant_scoped

    def execute_task(self, task_type: str, task_payload: dict) -> dict:
        """Execute a typed task against the Agency-Agents role enforcement.

        Returns a standardized result dict:
          {"status": "PENDING|RUNNING|COMPLETED|FAILED|DEAD_LETTERED",
           "result": {...}, "error_message": "..."}

        Never declares financial settlement. can_declare_settlement always
        returns False.
        """
        try:
            if task_type == "get_role":
                role = str(task_payload.get("role", ""))
                result = self.get_role(role)
                return {
                    "status": "COMPLETED",
                    "result": {
                        "role": result.role if result else None,
                        "title": result.title if result else None,
                        "description": result.description if result else None,
                        "permissions": sorted(result.permissions) if result else [],
                        "prohibited_actions": sorted(result.prohibited_actions) if result else [],
                        "tenant_scoped": result.tenant_scoped if result else None,
                    } if result else None,
                    "error_message": None if result else f"Unknown role: {role}",
                }
            elif task_type == "list_roles":
                return {
                    "status": "COMPLETED",
                    "result": {
                        "roles": [
                            {
                                "role": r.role,
                                "title": r.title,
                                "description": r.description,
                                "permissions": sorted(r.permissions),
                                "prohibited_actions": sorted(r.prohibited_actions),
                                "tenant_scoped": r.tenant_scoped,
                            }
                            for r in self.list_roles()
                        ]
                    },
                    "error_message": None,
                }
            elif task_type == "assign_role":
                agent_id = str(task_payload.get("agent_id", ""))
                role = str(task_payload.get("role", ""))
                success = self.assign_role(agent_id, role)
                return {
                    "status": "COMPLETED",
                    "result": {"agent_id": agent_id, "role": role, "assigned": success},
                    "error_message": None if success else f"Unknown role: {role}",
                }
            elif task_type == "get_agent_role":
                agent_id = str(task_payload.get("agent_id", ""))
                role = self.get_agent_role(agent_id)
                return {
                    "status": "COMPLETED",
                    "result": {"agent_id": agent_id, "role": role},
                    "error_message": None,
                }
            elif task_type == "check_permission":
                agent_id = str(task_payload.get("agent_id", ""))
                permission = str(task_payload.get("permission", ""))
                allowed = self.check_permission(agent_id, permission)
                return {
                    "status": "COMPLETED",
                    "result": {"agent_id": agent_id, "permission": permission, "allowed": allowed},
                    "error_message": None,
                }
            elif task_type == "check_prohibited":
                agent_id = str(task_payload.get("agent_id", ""))
                action = str(task_payload.get("action", ""))
                prohibited = self.check_prohibited(agent_id, action)
                return {
                    "status": "COMPLETED",
                    "result": {"agent_id": agent_id, "action": action, "prohibited": prohibited},
                    "error_message": None,
                }
            elif task_type == "can_declare_settlement":
                agent_id = str(task_payload.get("agent_id", ""))
                allowed = self.can_declare_settlement(agent_id)
                return {
                    "status": "COMPLETED",
                    "result": {"agent_id": agent_id, "can_declare_settlement": allowed},
                    "error_message": None,
                }
            elif task_type == "is_tenant_scoped":
                agent_id = str(task_payload.get("agent_id", ""))
                scoped = self.is_tenant_scoped(agent_id)
                return {
                    "status": "COMPLETED",
                    "result": {"agent_id": agent_id, "tenant_scoped": scoped},
                    "error_message": None,
                }
            else:
                return {
                    "status": "FAILED",
                    "result": None,
                    "error_message": f"Unknown task type: {task_type}",
                }
        except Exception as exc:  # noqa: BLE001
            return {
                "status": "FAILED",
                "result": None,
                "error_message": str(exc),
            }
