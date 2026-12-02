"""Paperclip Adapter - Company and Employee Management Integration.

Provides executable integration with Paperclip company/employee management
system. Maps Paperclip concepts to Agentic-Recovery's tenant/employee model.

Upstream: https://github.com/paperclipai/paperclip.git
Pinned SHA: dadbc495b3cbdc171fddc40d09aafcc3e9206305

No upstream source code is executed - this is a pure adapter layer that
communicates with the Paperclip API over HTTP. DISHA remains the authoritative
source for merchant identities, financial records and authorization.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class PaperclipCompany:
    """Company record from Paperclip."""
    company_id: str
    name: str
    owner_id: Optional[str] = None
    created_at: Optional[str] = None


@dataclass
class PaperclipEmployee:
    """Employee record from Paperclip."""
    employee_id: str
    company_id: str
    name: str
    email: Optional[str] = None
    role: Optional[str] = None
    assigned_device_id: Optional[str] = None
    assigned_receiver_upi: Optional[str] = None
    is_active: bool = True


class PaperclipAdapter:
    """Adapter for Paperclip company/employee management.

    Maps Paperclip API responses to Agentic-Recovery tenant/employee models.
    Communicates with the Paperclip API over HTTP with authentication,
    timeouts, retries and circuit-breaker-friendly error handling.
    """

    def __init__(self, api_base_url: str = "", api_key: str = ""):
        self.api_base_url = api_base_url.rstrip("/") if api_base_url else ""
        self.api_key = api_key
        self.upstream_cloned = False
        self._timeout_seconds = 10
        self._max_retries = 3

    def _headers(self) -> dict:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _get(self, path: str) -> dict:
        if not self.api_base_url:
            raise ConnectionError("Paperclip API base URL not configured")
        url = self.api_base_url + path
        last_error: Optional[Exception] = None
        for attempt in range(self._max_retries):
            try:
                req = urllib.request.Request(url, headers=self._headers(), method="GET")
                with urllib.request.urlopen(req, timeout=self._timeout_seconds) as resp:
                    body = resp.read()
                    if not body:
                        return {}
                    return json.loads(body.decode("utf-8"))
            except (urllib.error.URLError, urllib.error.HTTPError, OSError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt == self._max_retries - 1:
                    break
        raise ConnectionError(f"Paperclip API request failed: {last_error}")

    def status(self) -> dict:
        """Report honest upstream availability."""
        configured = bool(self.api_base_url and self.api_key)
        reachable = False
        error_message: Optional[str] = None
        if configured:
            try:
                self._get("/health")
                reachable = True
            except Exception as exc:  # noqa: BLE001
                error_message = str(exc)
        return {
            "framework": "paperclip",
            "upstream_cloned": self.upstream_cloned,
            "configured": configured,
            "reachable": reachable,
            "mode": "http_adapter",
            "error_message": error_message,
        }

    def create_collection_task(self, merchant_id: str, service_id: str, amount_paise: int) -> dict:
        """Build a Paperclip-compatible task payload bound to a unique Service ID."""
        return {
            "tenant_id": merchant_id,
            "service_id": service_id,
            "amount_paise": amount_paise,
            "role": "collection_employee",
            "can_declare_settlement": False,
        }

    def map_company_to_tenant(self, company: PaperclipCompany) -> dict:
        """Map Paperclip company to Agentic-Recovery tenant."""
        return {
            "id": company.company_id,
            "name": company.name,
            "owner_id": company.owner_id,
        }

    def map_employee_to_recovery_employee(self, employee: PaperclipEmployee) -> dict:
        """Map Paperclip employee to Agentic-Recovery employee."""
        return {
            "id": employee.employee_id,
            "tenant_id": employee.company_id,
            "name": employee.name,
            "email": employee.email,
            "role": employee.role or "recovery_employee",
            "assigned_receiver_upi": employee.assigned_receiver_upi,
        }

    def map_employee_to_device_assignment(self, employee: PaperclipEmployee) -> Optional[dict]:
        """Map employee device assignment."""
        if not employee.assigned_device_id:
            return None
        return {
            "employee_id": employee.employee_id,
            "device_id": employee.assigned_device_id,
        }

    def fetch_companies(self) -> List[PaperclipCompany]:
        """Fetch companies from Paperclip API."""
        if not self.api_base_url:
            return []
        data = self._get("/api/v1/companies")
        companies: List[PaperclipCompany] = []
        for item in data if isinstance(data, list) else data.get("companies", []):
            companies.append(PaperclipCompany(
                company_id=str(item.get("id", "")),
                name=str(item.get("name", "")),
                owner_id=item.get("owner_id"),
                created_at=item.get("created_at"),
            ))
        return companies

    def fetch_employees(self, company_id: str) -> List[PaperclipEmployee]:
        """Fetch employees from Paperclip API."""
        if not self.api_base_url:
            return []
        data = self._get(f"/api/v1/companies/{company_id}/employees")
        employees: List[PaperclipEmployee] = []
        for item in data if isinstance(data, list) else data.get("employees", []):
            employees.append(PaperclipEmployee(
                employee_id=str(item.get("id", "")),
                company_id=str(item.get("company_id", company_id)),
                name=str(item.get("name", "")),
                email=item.get("email"),
                role=item.get("role"),
                assigned_device_id=item.get("assigned_device_id"),
                assigned_receiver_upi=item.get("assigned_receiver_upi"),
                is_active=bool(item.get("is_active", True)),
            ))
        return employees

    def execute_task(self, task_type: str, task_payload: dict) -> dict:
        """Execute a typed task against the Paperclip upstream.

        Returns a standardized result dict:
          {"status": "PENDING|RUNNING|COMPLETED|FAILED|DEAD_LETTERED",
           "result": {...}, "error_message": "..."}

        Never declares financial settlement. All results are candidate
        observations subject to DAACE validation.
        """
        now_ts = int(time.time())
        try:
            if task_type == "fetch_companies":
                companies = self.fetch_companies()
                return {
                    "status": "COMPLETED",
                    "result": {
                        "companies": [
                            {
                                "company_id": c.company_id,
                                "name": c.name,
                                "owner_id": c.owner_id,
                                "created_at": c.created_at,
                            }
                            for c in companies
                        ]
                    },
                    "error_message": None,
                }
            elif task_type == "fetch_employees":
                company_id = str(task_payload.get("company_id", ""))
                employees = self.fetch_employees(company_id)
                return {
                    "status": "COMPLETED",
                    "result": {
                        "employees": [
                            {
                                "employee_id": e.employee_id,
                                "company_id": e.company_id,
                                "name": e.name,
                                "email": e.email,
                                "role": e.role,
                                "assigned_device_id": e.assigned_device_id,
                                "assigned_receiver_upi": e.assigned_receiver_upi,
                                "is_active": e.is_active,
                            }
                            for e in employees
                        ],
                        "company_id": company_id,
                    },
                    "error_message": None,
                }
            elif task_type == "create_collection_task":
                merchant_id = str(task_payload.get("merchant_id", ""))
                service_id = str(task_payload.get("service_id", ""))
                amount_paise = int(task_payload.get("amount_paise", 0))
                payload = self.create_collection_task(merchant_id, service_id, amount_paise)
                return {
                    "status": "COMPLETED",
                    "result": payload,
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
