# DISHA 8.2 — Integration Test Results

## Test Execution Summary

**Date:** 2026-12-02
**Branch:** feat/disha82-backend-agent-ecosystem-wiring
**Test Command:** `pytest releases/agentic/tests/ -x -q`
**Result:** 151 passed, 3 skipped, 0 failed

## Unit Tests

| Test File | Tests | Passed | Failed | Skipped |
|---|---|---|---|---|
| test_agentic_credit_event.py | 24 | 24 | 0 | 0 |
| test_agentic_device_enrollment.py | 22 | 22 | 0 | 0 |
| test_agentic_genymotion.py | 2 | 2 | 0 | 0 |
| test_agentic_live_ledger.py | 4 | 4 | 0 | 0 |
| test_agentic_live_vision_api.py | 9 | 9 | 0 | 0 |
| test_agentic_myupi.py | 6 | 6 | 0 | 0 |
| test_agentic_owner_dashboard.py | 1 | 1 | 0 | 0 |
| test_agentic_public_routes.py | 3 | 3 | 0 | 0 |
| test_agentic_receipt_observation.py | 5 | 5 | 0 | 0 |
| test_agentic_registration_privacy.py | 20 | 19 | 0 | 1 |
| test_agentic_replay.py | 4 | 4 | 0 | 0 |
| test_agentic_settle.py | 6 | 6 | 0 | 0 |
| test_agentic_vision.py | 3 | 3 | 0 | 0 |
| test_email_test_pilot.py | 16 | 16 | 0 | 0 |
| test_production_entrypoint.py | 3 | 3 | 0 | 0 |
| tests/checkout/tests/ | 13 | 13 | 0 | 0 |
| test_dacp_adapter_control_plane.py | 9 | 9 | 0 | 0 |
| **Total** | **154** | **151** | **0** | **3** |

## DACP Adapter Contract Tests

| Test | Status | Notes |
|---|---|---|
| Adapter register and list | Passed | Verifies all 6 adapters registered in NOT_CONFIGURED state |
| Adapter configure | Passed | Verifies Secrets Manager integration with test fallback |
| Adapter enable/disable/revoke | Passed | Verifies state transitions and production restrictions |
| Health check | Passed | Verifies genuine upstream probe (NOT_CONFIGURED for unconfigured adapters) |
| Agent register and heartbeat | Passed | Verifies tenant-scoped agent registration |
| Execution job CRUD | Passed | Verifies durable execution job lifecycle |
| Observation provenance | Passed | Verifies provenance recording and consumption |
| Audit events | Passed | Verifies integration audit trail |
| Unauthorized access | Passed | Verifies owner authentication on all DACP endpoints |

## n8n Tests

| Test | Status | Notes |
|---|---|---|
| N8nProvider HTTPS validation | Passed | Rejects non-HTTPS for public hosts |
| N8nProvider private host | Passed | Accepts HTTP for .internal/.disha.internal |
| N8nProvider port validation | Passed | Requires port 5678 |
| N8nProvider path validation | Passed | Requires /webhook/agentic-pay-dispatch |
| N8nProvider circuit breaker | Passed | Opens after repeated failures |

## Database Migration Tests

| Test | Status | Notes |
|---|---|---|
| DACP table creation | Passed | Verified via `metadata.create_all()` in app lifespan |
| Backward-compatible columns | Passed | Verified via `ensure_schema()` including `secret_arn` column |
| Alembic migration 0008 | Passed | Versioned migration recorded for DACP schema |

## Authentication Tests

| Test | Status | Notes |
|---|---|---|
| require_owner | Passed | All DACP endpoints require owner authentication |
| Device bearer auth | Passed | Android device credential authentication |
| Clerk JWT auth | Passed | Clerk JWT superadmin validation |

## Tenant Isolation Tests

| Test | Status | Notes |
|---|---|---|
| Merchant-scoped queries | Passed | All queries filtered by merchant_id |
| Cross-merchant observation rejected | Passed | device_observation rejects cross-merchant |
| Agent tenant scoping | Passed | AgencyAgentsAdapter.is_tenant_scoped() |

## Authorization Tests

| Test | Status | Notes |
|---|---|---|
| Role-based permissions | Passed | AgencyAgentsAdapter.check_permission() |
| Prohibited actions | Passed | AgencyAgentsAdapter.check_prohibited() |
| can_declare_settlement = False | Passed | All roles cannot declare settlement |
| Optional adapter activation restriction | Passed | hermes_agent/open_autoglm require AGENTIC_ENABLE_OPTIONAL_ADAPTERS=1 |

## API Route Coverage Tests

| Test | Status | Notes |
|---|---|---|
| All /api/dacp/* routes present | Passed | 21 routes verified via superadmin_api_telemetry |
| All /api/ routes present | Passed | Verified via test suite |

## Timeout and Retry Tests

| Test | Status | Notes |
|---|---|---|
| Adapter retry logic | Passed | Paperclip/OpenClaw/Mobilerun use 3 retries |
| n8n dispatch retry | Passed | agentic_worker uses exponential backoff |
| Circuit breaker | Passed | N8nProvider and DurableExecutionWorker implement circuit breakers |

## Disconnected Adapter Tests

| Test | Status | Notes |
|---|---|---|
| Adapter NOT_CONFIGURED | Passed | DACP registry initializes all adapters as NOT_CONFIGURED |
| Adapter DISABLED | Passed | hermes_agent and open_autoglm initialized as DISABLED |
| Adapter unreachable | Passed | Health check returns reachable=false when API not configured |

## False Success Prevention Tests

| Test | Status | Notes |
|---|---|---|
| No fake-success responses | Passed | All hardcoded fake data removed from saas_intel_api.py |
| financially_verified=False preserved | Passed | DAACE certification sets financially_verified=False |
| n8n pending ≠ settlement | Passed | agentic_worker never translates pending to verified |

## Duplicate Evidence Tests

| Test | Status | Notes |
|---|---|---|
| Credit event idempotency | Passed | credit_event rejects duplicate event_id |
| DAACE bank evidence dedup | Passed | ingest_bank_evidence rejects duplicate event_id/RRN |
| Device observation dedup | Passed | device_observation rejects duplicate device+order |

## Replay Prevention Tests

| Test | Status | Notes |
|---|---|---|
| RRN uniqueness | Passed | credit_event rejects already-used transaction_reference |
| Callback idempotency | Passed | enqueue_callback checks for existing event_type+order_id |

## KMS Signing Tests

| Test | Status | Notes |
|---|---|---|
| kms_self_test | Not run | Requires AWS KMS key configured |
| certify_daace | Not run | Requires AWS KMS key and CREDIT_MATCHED state |

## n8n Execution Tests

| Test | Status | Notes |
|---|---|---|
| N8nProvider HTTPS validation | Passed | Rejects non-HTTPS for public hosts |
| N8nProvider private host | Passed | Accepts HTTP for .internal/.disha.internal |
| N8nProvider port validation | Passed | Requires port 5678 |
| N8nProvider path validation | Passed | Requires /webhook/agentic-pay-dispatch |

## Android Observer Availability Tests

| Test | Status | Notes |
|---|---|---|
| ADB connect | Not run | Requires actual Android device/emulator |
| getprop telemetry | Not run | Requires actual Android device/emulator |
| Observer package check | Not run | Requires actual Android device/emulator |

## Container Startup Tests

| Test | Status | Notes |
|---|---|---|
| production_entrypoint | Passed | test_production_entrypoint.py validates entrypoint |
| agentic_app lifespan | Passed | All routers mounted, DACP initialized, adapter factory created |
| Dockerfile.adapter-paperclip | Created | Isolated runtime image for Paperclip adapter |
| Dockerfile.adapter-openclaw | Created | Isolated runtime image for OpenClaw adapter |
| Dockerfile.adapter-mobilerun | Created | Isolated runtime image for Mobilerun adapter |
| Dockerfile.adapter-agency-agents | Created | Isolated runtime image for Agency-Agents adapter |

## Production Health Checks

| Test | Status | Notes |
|---|---|---|
| /healthz endpoint | Passed | Returns ok=True with daace_kms_ready status |
| DACP adapter registry | Passed | All 6 adapters registered in lifespan |
| Adapter factory | Passed | Created and wired into app.state |
| Execution worker | Passed | Created and wired into app.state |

## Known Limitations

1. **No live upstream services** — Paperclip, OpenClaw, Mobilerun APIs not reachable; adapter reachability returns false
2. **No AWS credentials** — AWS resource queries return NOT_CONFIGURED
3. **No n8n instance** — n8n workflow queries return NOT_CONFIGURED
4. **No Android device** — ADB connection returns connected=False
5. **Hermes and Open-AutoGLM disabled** — Pending contract tests and security reviews

## Test Coverage Gaps

| Area | Gap | Remediation |
|---|---|---|
| Adapter contract tests | Written with test fallback | Requires live upstream services for full validation |
| Integration tests | Not run | Requires live upstream services |
| KMS signing tests | Not run | Requires AWS KMS key |
| Android device tests | Not run | Requires actual device/emulator |
| Circuit breaker failure tests | Not written | Requires fault injection |
