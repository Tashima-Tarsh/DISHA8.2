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

    def __init__(self):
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
