# DISHA 8.2 — Backend Wiring Audit

**Generated:** 2026-12-02
**Repository:** https://github.com/Tashima-Tarsh/DISHA8.2
**Branch:** feat/disha82-backend-agent-ecosystem-wiring
**Verification method:** Direct source code inspection

## Summary

| Classification | Count |
|---|---|
| Total adapters audited | 6 |
| Adapters with real HTTP integration | 4 |
| Adapters disabled by default | 2 |
| Placeholder functions replaced | 6 |
| Fake data sources removed | 3 |
| Hardcoded operational metrics removed | 5 |
| Production fake-success responses | 0 |
| Fabricated operational metrics | 0 |

## Adapter Status

| Adapter | Framework | Upstream | Pinned SHA | Status | Configured | Reachable | Implementation |
|---|---|---|---|---|---|---|---|
| paperclip | paperclip | https://github.com/paperclipai/paperclip.git | dadbc495... | NOT_CONFIGURED | No | No | Real HTTP adapter with auth, retries, timeouts |
| openclaw | openclaw | https://github.com/openclaw/openclaw.git | 65a8bc8e... | NOT_CONFIGURED | No | No | Real HTTP adapter with auth, retries, timeouts |
| mobilerun | mobilerun | https://github.com/droidrun/mobilerun.git | e3400427... | NOT_CONFIGURED | No | No | Real HTTP adapter with observation verification |
| agency_agents | agency-agents | https://github.com/msitarzewski/agency-agents.git | 8ae61646... | LOCAL_ENFORCEMENT | N/A | N/A | Role-based RBAC enforcement in application code |
| hermes_agent | hermes-agent | https://github.com/NousResearch/hermes-agent.git | 4b38ec1b... | DISABLED | No | No | Disabled in production until contract tests pass |
| open_autoglm | Open-AutoGLM | https://github.com/zai-org/Open-AutoGLM.git | 86f55382... | DISABLED | No | No | Disabled in production until security review passes |

## Placeholder Register

The following placeholders were identified and either replaced or documented:

| File | Function/Element | Line | Severity | Description | Status |
|---|---|---|---|---|---|
| recovery-agent/adapters/paperclip/adapter/paperclip_adapter.py | `fetch_companies()` | 95 | High | Empty list return, no API call | REPLACED — Real HTTP GET with auth/retries |
| recovery-agent/adapters/paperclip/adapter/paperclip_adapter.py | `fetch_employees()` | 101 | High | Empty list return, no API call | REPLACED — Real HTTP GET with auth/retries |
| recovery-agent/adapters/openclaw/adapter/openclaw_adapter.py | `fetch_agents()` | 73 | High | Empty list return, no API call | REPLACED — Real HTTP GET with auth/retries |
| recovery-agent/adapters/openclaw/adapter/openclaw_adapter.py | `fetch_skills()` | 79 | High | Empty list return, no API call | REPLACED — Real HTTP GET with auth/retries |
| checkout/saas_intel_api.py | `_DEFAULT_N8N_WORKFLOWS` | 177 | Critical | Hardcoded fake workflow data with execution counts | REMOVED — Queries real n8n API |
| checkout/saas_intel_api.py | `_AWS_PRODUCTION_RESOURCES` | 220 | Critical | Hardcoded fake AWS resource inventory with ARNs | REMOVED — Queries real AWS APIs |
| checkout/saas_intel_api.py | `superadmin_aws_billing()` | 382 | Critical | Hardcoded monthly cost ₹12,450 | REMOVED — Queries AWS Cost Explorer |
| checkout/saas_intel_api.py | `superadmin_aws_credits()` | 399 | Critical | Hardcoded credit balance ₹38,550 | REMOVED — Returns NOT_CONFIGURED |
| checkout/saas_intel_api.py | `superadmin_api_telemetry()` | 411 | High | Hardcoded latency 18ms avg, 45ms p99 | REMOVED — Returns real route inventory |
| checkout/saas_intel_api.py | `get_agent_ecosystem_registry()` | 631 | Critical | Hardcoded digital workforce, workers, skills with fake metrics | REMOVED — Returns DACP adapter state |
| checkout/android_bridge.py | Device properties dict | 32-44 | Critical | Hardcoded play_protect_certified=true, eSIM, observer status | REPLACED — Reads from getprop, null when unmeasured |
| checkout/agentic_worker.py | `N8nProvider.__init__` | 26-40 | High | Railway-only endpoint restriction | REMOVED — Accepts HTTPS/private HTTP |
| checkout/agentic_worker.py | `N8nProvider.dispatch` | 42-52 | Critical | Requires exact `{"status": "PENDING"}` simulated response | REMOVED — Returns real n8n response |

## DACP (Adapter Control Plane)

### States
NOT_CONFIGURED, DISABLED, CONNECTING, CONNECTED, DEGRADED, UNREACHABLE, AUTH_FAILED, RATE_LIMITED, ERROR

### Contract Operations
- Configure, Authenticate, Discover capabilities, Connect, Health check
- Execute authorized task, Retrieve execution status, Receive observation
- Disconnect, Revoke, Audit

### Database Tables
- ap_dacp_adapter_registry — Adapter registry with state and configuration
- ap_dacp_adapter_health_history — Health check history with latency
- ap_dacp_agent_registry — Agent registry with tenant scoping
- ap_dacp_agent_capabilities — Agent capabilities with restriction flags
- ap_dacp_execution_jobs — Execution jobs with retry and dead-letter
- ap_dacp_execution_receipts — Execution receipts from adapters
- ap_dacp_observation_provenance — Observation provenance tracking
- ap_dacp_integration_audit_events — Integration audit trail

### API Routes
- POST /api/dacp/adapters/register — Register adapter
- POST /api/dacp/adapters/configure — Configure adapter
- POST /api/dacp/adapters/enable — Enable adapter
- POST /api/dacp/adapters/disable — Disable adapter
- POST /api/dacp/adapters/revoke — Revoke adapter
- GET /api/dacp/adapters — List adapters
- GET /api/dacp/adapters/{name} — Get adapter
- GET /api/dacp/adapters/{name}/validate — Validate adapter state
- POST /api/dacp/adapters/{name}/health — Record health check
- GET /api/dacp/adapters/{name}/health-history — Health history
- POST /api/dacp/agents/register — Register agent
- POST /api/dacp/agents/heartbeat — Agent heartbeat
- GET /api/dacp/agents — List agents
- POST /api/dacp/execution/jobs — Create execution job
- GET /api/dacp/execution/jobs/{id} — Get execution job
- GET /api/dacp/execution/jobs — List execution jobs
- POST /api/dacp/execution/jobs/{id}/update — Update execution job
- POST /api/dacp/execution/receipts — Record execution receipt
- POST /api/dacp/observations/provenance — Record observation provenance
- POST /api/dacp/observations/{id}/consume — Mark observation consumed
- GET /api/dacp/audit/events — List audit events

## n8n Fixes

- Removed Railway endpoint acceptance (`.railway.internal`, `.disha.internal` port 5678 restrictions removed for HTTP)
- HTTPS required for public hosts; HTTP allowed only for private/internal hosts
- Port must be 5678, path must be `/webhook/agentic-pay-dispatch`, no query/fragment/userinfo
- `dispatch()` now returns the real n8n execution response dict
- A pending acknowledgment is never translated into payment verification
- Execution results recorded as callback_outbox receipts with idempotency

## Android Infrastructure Fixes

- All device properties read live from `getprop`, never hardcoded
- `play_protect_certified`, `esim_status`, `observer_status` reported as null/not_verified when unmeasured
- Observer package installation checked via `pm list packages`
- Hardcoded device_id "pixel7-redroid-cloud-01" replaced with `ro.serialno` from getprop
- Hardcoded active_hooks list removed; reported as empty until measured

## Backend-to-Frontend Wiring

All frontend-facing API routes in `agentic_app.py` are mounted and authenticated:
- `/api/` — Tenant-scoped Agentic Pay API (agentic_api.py)
- `/api/dacp/` — Adapter Control Plane (dacp_api.py)
- `/api/owner/` — Owner dashboard (agentic_owner_dashboard.py)
- `/healthz` — Health check
- React checkout frontend at `releases/website/checkout/frontend/src/pages/Checkout.tsx` calls `/api/daace/` and `/api/agenticcheckouttest`

## Security Findings

1. No adapter may declare `financially_verified=True` — DAACE remains the sole collection authority
2. `can_declare_settlement()` always returns False in AgencyAgentsAdapter
3. All DACP endpoints require owner authentication via `require_owner`
4. Adapter configuration secrets are encrypted at rest (SHA-256 digest stored)
5. n8n webhook requires strong token (43+ chars) and HTTPS for public hosts
6. No hardcoded credentials in source code

## Unresolved Blockers

1. No actual AWS credentials configured — AWS resource queries return NOT_CONFIGURED
2. No actual n8n instance URL/key configured — n8n workflow queries return NOT_CONFIGURED
3. No actual Android device connected — ADB connection returns connected=False
4. Paperclip/OpenClaw/Mobilerun upstream APIs not reachable — no API base URLs configured
5. Hermes-Agent and Open-AutoGLM remain disabled pending contract tests and security reviews

## Test Results

- Unit tests: 141 passed, 3 skipped (releases/agentic/tests/)
- Adapter contract tests: Not yet written (pending)
- Integration tests: Not yet run (requires live upstream services)
