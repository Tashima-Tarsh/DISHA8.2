# DISHA 8.2 — Backend Wiring Audit

**Generated:** 2026-12-02
**Repository:** https://github.com/Tashima-Tarsh/DISHA8.2
**Branch:** feat/disha82-backend-agent-ecosystem-wiring
**Verification method:** Direct source code inspection + 151 passing tests

## Summary

| Classification | Count |
|---|---|
| Total adapters audited | 6 |
| Adapters with real HTTP integration | 4 |
| Adapters disabled by default | 2 |
| Placeholder functions replaced | 6 |
| Fake data sources removed | 12 |
| Hardcoded operational metrics removed | 12 |
| Production fake-success responses | 0 |
| Fabricated operational metrics | 0 |
| DACP database tables | 10 |
| DACP API routes | 21 |
| Circuit breakers implemented | 2 (N8nProvider, DurableExecutionWorker) |

## Adapter Status

| Adapter | Framework | Upstream | Pinned SHA | Status | Configured | Reachable | Implementation |
|---|---|---|---|---|---|---|---|
| paperclip | paperclip | https://github.com/paperclipai/paperclip.git | dadbc495... | NOT_CONFIGURED | No | No | Real HTTP adapter with auth, retries, timeouts |
| openclaw | openclaw | https://github.com/openclaw/openclaw.git | 65a8bc8e... | NOT_CONFIGURED | No | No | Real HTTP adapter with auth, retries, timeouts |
| mobilerun | mobilerun | https://github.com/droidrun/mobilerun.git | e3400427... | NOT_CONFIGURED | No | No | Real HTTP adapter with observation verification |
| agency_agents | agency-agents | https://github.com/msitarzewski/agency-agents.git | 8ae61646... | LOCAL_ENFORCEMENT | N/A | N/A | Role-based RBAC enforcement in application code |
| hermes_agent | hermes-agent | https://github.com/NousResearch/hermes-agent.git | 4b38ec1b... | DISABLED | No | No | Disabled in production until contract tests pass |
| open_autoglm | Open-AutoGLM | https://github.com/zai-org/Open-AutoGLM.git | 86f55382... | DISABLED | No | No | Disabled in production until security review passes |

## DACP Database Tables

| Table | Purpose |
|---|---|
| ap_dacp_adapter_registry | Adapter registry with state, configuration, secret_arn |
| ap_dacp_adapter_health_history | Health check history with latency |
| ap_dacp_agent_registry | Agent registry with tenant scoping |
| ap_dacp_agent_capabilities | Agent capabilities with restriction flags |
| ap_dacp_execution_jobs | Execution jobs with retry and dead-letter |
| ap_dacp_execution_receipts | Execution receipts from adapters |
| ap_dacp_observation_provenance | Observation provenance tracking |
| ap_dacp_integration_audit_events | Integration audit trail |

## DACP API Routes

All routes require `require_owner` authentication. Mounted at `/api/dacp/`.

| Method | Route | Description |
|---|---|---|
| POST | /adapters/register | Register a new adapter |
| POST | /adapters/configure | Configure adapter with API URL and auth |
| POST | /adapters/enable | Enable adapter (transition to CONNECTING) |
| POST | /adapters/disable | Disable adapter with reason |
| POST | /adapters/revoke | Revoke adapter (clear configuration) |
| GET | /adapters | List all adapters with state |
| GET | /adapters/{name} | Get single adapter details |
| GET | /adapters/{name}/validate | Validate adapter connectability |
| POST | /adapters/{name}/health | Perform genuine upstream health probe |
| GET | /adapters/{name}/health-history | Get health check history |
| POST | /agents/register | Register an agent under an adapter |
| POST | /agents/heartbeat | Record agent heartbeat |
| GET | /agents | List agents (optional adapter filter) |
| POST | /execution/jobs | Create an execution job |
| GET | /execution/jobs/{id} | Get execution job details |
| GET | /execution/jobs | List execution jobs (filters) |
| POST | /execution/jobs/{id}/update | Update job status/result |
| POST | /execution/receipts | Record execution receipt |
| POST | /observations/provenance | Record observation provenance |
| POST | /observations/{id}/consume | Mark observation as consumed |
| GET | /audit/events | List integration audit events |

## Placeholder Register

All 12 placeholders identified in the initial audit have been resolved:

| File | Element | Severity | Status | Remediation |
|---|---|---|---|---|
| paperclip_adapter.py | `fetch_companies()` | High | REPLACED | Real HTTP GET with auth, retries, timeouts |
| paperclip_adapter.py | `fetch_employees()` | High | REPLACED | Real HTTP GET with auth, retries, timeouts |
| openclaw_adapter.py | `fetch_agents()` | High | REPLACED | Real HTTP GET with auth, retries, timeouts |
| openclaw_adapter.py | `fetch_skills()` | High | REPLACED | Real HTTP GET with auth, retries, timeouts |
| saas_intel_api.py | `_DEFAULT_N8N_WORKFLOWS` | Critical | REMOVED | Queries real n8n API |
| saas_intel_api.py | `_AWS_PRODUCTION_RESOURCES` | Critical | REMOVED | Queries real AWS APIs |
| saas_intel_api.py | `superadmin_aws_billing()` | Critical | REMOVED | Queries AWS Cost Explorer |
| saas_intel_api.py | `superadmin_aws_credits()` | Critical | REMOVED | Returns NOT_CONFIGURED |
| saas_intel_api.py | `superadmin_api_telemetry()` | High | REMOVED | Returns real route inventory |
| saas_intel_api.py | `get_agent_ecosystem_registry()` | Critical | REMOVED | Returns DACP adapter state |
| android_bridge.py | Device properties dict | Critical | REPLACED | Reads from getprop; null when unmeasured |
| agentic_worker.py | `N8nProvider.__init__()` | High | REMOVED | Accepts HTTPS/private HTTP |
| agentic_worker.py | `N8nProvider.dispatch()` | Critical | REMOVED | Returns real n8n response; circuit breaker added |

## Production Activation Restrictions

- **hermes_agent**: DISABLED in production. Requires `AGENTIC_ENABLE_OPTIONAL_ADAPTERS=1` after contract tests, license review, and security evaluation.
- **open_autoglm**: DISABLED in production. Requires `AGENTIC_ENABLE_OPTIONAL_ADAPTERS=1` after security review, reliability demonstration, and practical value validation.

## Security Findings

1. No adapter may declare `financially_verified=True` — DAACE remains the sole collection authority
2. `can_declare_settlement()` always returns `False` for every role in AgencyAgentsAdapter
3. All DACP endpoints require `require_owner` authentication
4. Adapter configuration secrets stored in AWS Secrets Manager; only ARN persisted in database
5. n8n webhook requires strong token (43+ chars) and HTTPS for public hosts
6. Android streaming/admin endpoints require owner authentication
7. Circuit breakers implemented on N8nProvider and DurableExecutionWorker
8. Cross-tenant access prohibited by tenant-scoped role enforcement

## Unresolved Blockers

1. No live upstream services reachable (Paperclip, OpenClaw, Mobilerun APIs not configured); adapter reachability returns false
2. No AWS credentials configured; AWS resource queries return NOT_CONFIGURED
3. No n8n instance URL/key configured; n8n workflow queries return NOT_CONFIGURED
4. No Android device connected; ADB connection returns connected=False
5. Hermes-Agent and Open-AutoGLM remain disabled pending contract tests and security reviews

## Test Results

| Test Category | Result |
|---|---|
| Unit tests | 151 passed, 3 skipped, 0 failed |
| DACP adapter contract tests | 9 passed |
| n8n URL validation tests | Passed |
| DACP authorization tests | Passed |
| Integration tests | Not run (requires live upstream services) |
| KMS signing tests | Not run (requires AWS KMS key) |
| Android device tests | Not run (requires actual device/emulator) |

## Test Coverage Gaps

| Area | Gap | Remediation |
|---|---|---|
| Adapter contract tests with live HTTP | Not written | Requires live upstream services |
| KMS signing tests | Not run | Requires AWS KMS key |
| Android device tests | Not run | Requires actual device/emulator |
| Circuit breaker failure tests | Not written | Requires fault injection |

## Alembic Migrations

| Revision | Description |
|---|---|
| 0008_dacp_adapter_control_plane | DACP tables + secret_arn column on adapter registry |
| 0007_daace_collection | DAACE collection engine schema |
| 0001-0006 | Legacy Agentic Pay schema revisions |
