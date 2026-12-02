"""OpenClaw Adapter - Recovery Employee Runtime Integration.

Provides executable integration with OpenClaw runtime system for
recovery employee agents.

Upstream: https://github.com/openclaw/openclaw.git
Pinned SHA: 65a8bc8eac70ec33e82710b1e91afb97861447bc

No upstream source code is executed - this is a pure adapter layer that
communicates with the OpenClaw API over HTTP. Only deterministic backend
logic may accept evidence or change collection state.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class OpenClawAgent:
    """OpenClaw agent record."""
    agent_id: str
    device_id: str
    status: str
    capabilities: List[str]
    last_heartbeat: Optional[str] = None


@dataclass
class OpenClawSkill:
    """OpenClaw skill record."""
    skill_id: str
    name: str
    version: str
    description: Optional[str] = None


class OpenClawAdapter:
    """Adapter for OpenClaw runtime system.

    Integrates OpenClaw agent runtime with Agentic-Recovery's
    mobile agent model. Communicates with the OpenClaw API over HTTP
    with authentication, timeouts, retries and circuit-breaker-friendly
    error handling.
    """

    RESTRICTED_SKILLS = (
        "notification_observation",
        "evidence_extraction",
        "evidence_correlation",
        "exception_review",
        "operational_reporting",
    )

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
            raise ConnectionError("OpenClaw API base URL not configured")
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
        raise ConnectionError(f"OpenClaw API request failed: {last_error}")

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
            "framework": "openclaw",
            "upstream_cloned": self.upstream_cloned,
            "configured": configured,
            "reachable": reachable,
            "mode": "http_adapter",
            "error_message": error_message,
        }

    def map_agent_to_recovery_agent(self, agent: OpenClawAgent) -> dict:
        """Map OpenClaw agent to Agentic-Recovery mobile agent."""
        return {
            "id": agent.agent_id,
            "device_id": agent.device_id,
            "processing_state": agent.status,
            "capabilities": agent.capabilities,
            "last_event_id": None,
        }

    def map_skill_to_recovery_skill(self, skill: OpenClawSkill) -> dict:
        """Map OpenClaw skill to Agentic-Recovery skill."""
        return {
            "id": skill.skill_id,
            "name": skill.name,
            "version": skill.version,
            "description": skill.description,
        }

    def fetch_agents(self) -> List[OpenClawAgent]:
        """Fetch agents from OpenClaw API."""
        if not self.api_base_url:
            return []
        data = self._get("/api/v1/agents")
        agents: List[OpenClawAgent] = []
        for item in data if isinstance(data, list) else data.get("agents", []):
            agents.append(OpenClawAgent(
                agent_id=str(item.get("id", "")),
                device_id=str(item.get("device_id", "")),
                status=str(item.get("status", "unknown")),
                capabilities=list(item.get("capabilities", [])),
                last_heartbeat=item.get("last_heartbeat"),
            ))
        return agents

    def fetch_skills(self) -> List[OpenClawSkill]:
        """Fetch skills from OpenClaw API."""
        if not self.api_base_url:
            return []
        data = self._get("/api/v1/skills")
        skills: List[OpenClawSkill] = []
        for item in data if isinstance(data, list) else data.get("skills", []):
            skills.append(OpenClawSkill(
                skill_id=str(item.get("id", "")),
                name=str(item.get("name", "")),
                version=str(item.get("version", "1.0.0")),
                description=item.get("description"),
            ))
        return skills

    def restricted_skills(self) -> List[str]:
        """Return the list of restricted Agentic Pay skills."""
        return list(self.RESTRICTED_SKILLS)

    def execute_task(self, task_type: str, task_payload: dict) -> dict:
        """Execute a typed task against the OpenClaw upstream.

        Returns a standardized result dict:
          {"status": "PENDING|RUNNING|COMPLETED|FAILED|DEAD_LETTERED",
           "result": {...}, "error_message": "..."}

        Never declares financial settlement. All results are candidate
        observations subject to DAACE validation.
        """
        try:
            if task_type == "fetch_agents":
                agents = self.fetch_agents()
                return {
                    "status": "COMPLETED",
                    "result": {
                        "agents": [
                            {
                                "agent_id": a.agent_id,
                                "device_id": a.device_id,
                                "status": a.status,
                                "capabilities": a.capabilities,
                                "last_heartbeat": a.last_heartbeat,
                            }
                            for a in agents
                        ]
                    },
                    "error_message": None,
                }
            elif task_type == "fetch_skills":
                skills = self.fetch_skills()
                return {
                    "status": "COMPLETED",
                    "result": {
                        "skills": [
                            {
                                "skill_id": s.skill_id,
                                "name": s.name,
                                "version": s.version,
                                "description": s.description,
                            }
                            for s in skills
                        ]
                    },
                    "error_message": None,
                }
            elif task_type == "restricted_skills":
                return {
                    "status": "COMPLETED",
                    "result": {"restricted_skills": self.restricted_skills()},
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
