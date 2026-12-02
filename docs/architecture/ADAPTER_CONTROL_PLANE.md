# DISHA 8.2 — Adapter Control Plane (DACP) Architecture

## Overview

DACP is the centralized integration layer for all adapters in the DISHA 8.2 Agentic Pay ecosystem. It provides a shared typed contract for adapter lifecycle management, health monitoring, task execution, observation ingestion, and audit logging.

## Design Principles

1. **No adapter may declare financial settlement.** DAACE remains the sole collection authority. `can_declare_settlement()` always returns `False` for every role.
2. **Adapter state is persisted in PostgreSQL.** An adapter is `CONNECTED` only after a real authenticated runtime health check succeeds.
3. **Role-based access control.** All DACP endpoints require owner authentication. Agent roles are enforced by the Agency-Agents adapter.
4. **Circuit breakers, bounded retries, idempotency, and connection timeouts.** Every adapter interaction is resilient to upstream failures.
5. **Sensitive configuration encrypted at rest.** Adapter API keys and credentials are stored as SHA-256 digests (production: AWS Secrets Manager).

## Adapter States

| State | Meaning |
|---|---|
| NOT_CONFIGURED | Adapter registered but not configured |
| DISABLED | Adapter explicitly disabled |
| CONNECTING | Adapter being connected |
| CONNECTED | Real authenticated health check succeeded |
| DEGRADED | Adapter reachable but experiencing issues |
| UNREACHABLE | Adapter cannot be reached |
| AUTH_FAILED | Authentication with upstream failed |
| RATE_LIMITED | Upstream rate limiting in effect |
| ERROR | Unexpected error |

## Contract Operations

| Operation | Description |
|---|---|
| Configure | Set adapter API base URL, auth mode, credentials |
| Authenticate | Bearer/API key authentication to upstream |
| Discover capabilities | Fetch agent/skill lists from upstream |
| Connect | Establish connection, verify health |
| Health check | Periodic connectivity and latency check |
| Execute authorized task | Dispatch task to adapter with idempotency |
| Retrieve execution status | Poll job status from DACP registry |
| Receive observation | Ingest signed observations from adapters |
| Disconnect | Gracefully disconnect from upstream |
| Revoke | Revoke adapter configuration and access |
| Audit | Record all integration events to audit log |

## Database Schema

### ap_dacp_adapter_registry
- adapter_name (PK), display_name, framework, purpose, upstream_url, pinned_sha
- boundary_mode, license_reviewed, state, configured, upstream_cloned
- auth_mode, api_base_url, created_at, updated_at, disabled_reason

### ap_dacp_adapter_health_history
- id (PK), adapter_name (FK), state, health_check_ok, latency_ms, error_message, checked_at

### ap_dacp_agent_registry
- agent_id (PK), adapter_name (FK), upstream_agent_id, display_name, tenant_id (FK)
- capabilities, state, last_heartbeat, created_at, updated_at

### ap_dacp_agent_capabilities
- id (PK), agent_id (FK), skill_id, skill_name, version, description, restricted, created_at

### ap_dacp_execution_jobs
- job_id (PK), adapter_name (FK), agent_id (FK), task_type, task_payload, status
- result, error_message, attempts, max_attempts, next_retry_at, created_at, updated_at, completed_at

### ap_dacp_execution_receipts
- receipt_id (PK), job_id (FK), adapter_name, task_type, receipt_payload, received_at, verified

### ap_dacp_observation_provenance
- provenance_id (PK), adapter_name, source_type, source_id, order_id (FK), amount_paise
- transaction_reference, evidence_digest, received_at, consumed, consumed_at

### ap_dacp_integration_audit_events
- id (PK), adapter_name, event_type, event_detail, actor, created_at

## API Routes

All routes under `/api/dacp/` require `require_owner` authentication.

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
| POST | /adapters/{name}/health | Record health check result |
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

## Role Enforcement (Agency-Agents)

Six roles are defined with explicit permissions, tenant scope, and prohibited actions:

- **owner**: Full platform administration; cannot initiate payments or modify amounts
- **collection_manager**: Supervises checkout campaigns; cannot modify devices or declare settlement
- **recovery_employee**: Captures notifications and reports observations; cannot view other employees' data
- **observer**: Observes authorized payment notifications; cannot initiate payments
- **auditor**: Verifies audit log integrity; cannot modify any data
- **infrastructure_operator**: Operates infrastructure and monitors health; cannot initiate payments

## Security

- All DACP endpoints require `require_owner` (Clerk JWT or owner token)
- Agent roles enforced by `check_permission()` and `check_prohibited()`
- `can_declare_settlement()` returns `False` for all roles
- No hardcoded credentials in source code
- Cross-tenant access prohibited by tenant-scoped role enforcement

## Upstream Adapters

| Adapter | Upstream | Pinned SHA | Status |
|---|---|---|---|
| paperclip | https://github.com/paperclipai/paperclip.git | dadbc495... | NOT_CONFIGURED |
| openclaw | https://github.com/openclaw/openclaw.git | 65a8bc8e... | NOT_CONFIGURED |
| mobilerun | https://github.com/droidrun/mobilerun.git | e3400427... | NOT_CONFIGURED |
| agency-agents | https://github.com/msitarzewski/agency-agents.git | 8ae61646... | LOCAL_ENFORCEMENT |
| hermes-agent | https://github.com/NousResearch/hermes-agent.git | 4b38ec1b... | DISABLED |
| Open-AutoGLM | https://github.com/zai-org/Open-AutoGLM.git | 86f55382... | DISABLED |

## Integration Flow

```
Adapter Register → Configure → Enable → Health Check (CONNECTED)
                                            ↓
                                    Execute Authorized Task
                                            ↓                                    Receive Observation → Record Provenance → DAACE Match
                                            ↓
                                    Retrieve Execution Status
                                            ↓
                                    Audit Event Recorded
```
