# disha-fullstack-wiring

> Architecture correction: AWS HTTPS checkout, merchant and Super Admin hosts already route to the dedicated Agentic Pay service. Do not mount its router on the separate legacy checkout database. This registry is a pre-fix source audit, not a live acceptance result. Legacy authenticated session diagnostic endpoints are implemented in this PR; actual frontend integration remains to be verified.

Project-specific Agent Skill for DISHA 8.2 full-stack wiring verification and repair.

## Purpose

Enforce the complete frontend→backend integration chain for every production feature:

```
User Interface
  → User Interaction
  → Frontend Handler
  → Typed API Client
  → Authentication
  → Backend Endpoint
  → Authorization
  → Business Logic
  → Database Transaction
  → Event Publication
  → API Response
  → Frontend State Update
  → User Feedback
  → Audit Log
```

No feature is complete until every link in this chain is verified against actual source code.

## When to load

Load this skill before any full-stack wiring audit, frontend-backend integration work, API contract verification, or dead-code removal in the DISHA 8.2 repository.

## Scope

- `releases/checkout-workflow/checkout/` — checkout service (FastAPI + static frontend)
- `releases/agentic/checkout/` — agentic pay service (FastAPI)
- `releases/website/checkout/frontend/` — public website (Vite + React)
- `docs/audit/` — wiring registry output

## Integration chain verification steps

For every feature (portal page, button, form, dashboard stat, real-time stream):

1. **Identify the frontend file** (HTML/JS) and the user interaction (click, submit, poll, SSE).
2. **Find the API call** (fetch/axios/EventSource/WebSocket) — method, path, request body shape.
3. **Verify the backend endpoint exists** — route decorator + handler function in server.py / agentic_api.py / mounted routers.
4. **Verify HTTP method matches** (GET vs POST vs PUT vs DELETE).
5. **Verify request/response schemas** match between frontend and backend Pydantic models.
6. **Verify authentication** — bearer token, session, or API token required and enforced.
7. **Verify authorization** — merchant/agent/super-admin role check, tenant isolation.
8. **Verify business logic** — handler calls the correct service function (orchestrator, matcher, settlement).
9. **Verify database transaction** — SQLAlchemy insert/update/select against the correct table with constraints.
10. **Verify event publication** — callback outbox, SSE broadcast, n8n trigger where applicable.
11. **Verify API response** — status code and body shape match frontend expectations.
12. **Verify frontend state update** — DOM/state reflects backend response, loading/error/empty states handled.
13. **Verify user feedback** — toast, status badge, timer, receipt shown to user.
14. **Verify audit log** — `events` table or `audit` table write for the action.

## Classification of each feature

- `fully_wired` — all 14 chain links verified against source
- `partially_wired` — some links verified, others missing or stubbed
- `missing_backend` — frontend calls an endpoint that does not exist
- `missing_frontend_integration` — backend endpoint exists but no frontend calls it
- `incorrect_api_contract` — method/path/schema mismatch
- `authorization_failure` — endpoint missing role/tenant enforcement
- `database_integration_failure` — query targets wrong table or missing constraint
- `infrastructure_failure` — endpoint returns 503 / not configured
- `externally_blocked` — depends on external system (Android, carrier, bank) not verifiable locally
- `verified_obsolete` — confirmed dead code, safe to remove

## Known wiring gaps (as of this session)

These are source-verified, not speculative:

| # | Gap | Evidence |
|---|-----|----------|
| 1 | `agentic_api.router` not mounted in `server.py` | `server.py:80-82` includes admin_router, saas_router, recovery_router but **not** agentic_api.router. Agentic Pay endpoints (credit-event ingestion, device pairing, order management) are unreachable through the checkout service. |
| 2 | `POST /api/sessions/{sid}/txn-event` called by frontend, not implemented | `agentic_assets/checkout.js:22` calls `endpoint + '/txn-event'`; `server.py` has no `/txn-event` route. |
| 3 | `POST /api/sessions/{sid}/verify` called by frontend, not implemented | `agentic_assets/checkout.js:329` calls `endpoint + '/verify'`; `server.py` has no `/verify` route. (`agentic_api.py` has `/checkout/{order_id}/verify` — different path.) |
| 4 | `static/checkout.html` uses hardcoded demo data | `static/checkout.html:250-256` initializes `checkoutData` with `demo-checkout-001` / `merchant@upi`; no real backend fetch on load. |
| 5 | No SSE/WebSocket automatic browser callback | checkout relies on manual `GET /api/sessions/{sid}` polling (`checkout.js:74`); no `/stream` or SSE endpoint. |
| 6 | Android workspace endpoints return 503 | `server.py:497-529` all `/api/android/workspace/*` raise `HTTPException(503, "Android Workspace authentication not configured")`. |
| 7 | Duplicate `/api/callback/dispatch` | defined in both `server.py:740` and `agentic_api.py:1264`; mounting agentic_api.router would conflict. |

## Skill actions

### `audit`
Scan a portal's HTML/JS files and enumerate every API call, then cross-reference against backend routes. Output a wiring status per feature.

### `registry`
Generate `docs/audit/fullstack-wiring-matrix.json` and `docs/audit/fullstack-wiring-matrix.md` from actual source code (not speculation).

### `repair`
Validate service boundaries and ingress, add missing endpoints, remove duplicate endpoints within the same service, replace hardcoded demo data with real backend fetches. Preserve financial safeguards (fail-closed `financially_verified`).

## Constraints (Ponytail)

- Simplest correct implementation wins; no speculative abstractions.
- Do not mount duplicate routers that create conflicting routes.
- Do not weaken `financially_verified` fail-closed behavior.
- Do not delete financial history or migrations.
- Every fix must have a corresponding test or registry entry.
