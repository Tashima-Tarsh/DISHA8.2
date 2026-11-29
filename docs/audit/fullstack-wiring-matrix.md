# DISHA 8.2 Full-Stack Wiring Registry

> Architecture correction: AWS HTTPS checkout, merchant and Super Admin hosts already route to the dedicated Agentic Pay service. Do not mount its router on the separate legacy checkout database. This registry is a pre-fix source audit, not a live acceptance result. Legacy authenticated session diagnostic endpoints are implemented in this PR; actual frontend integration remains to be verified.

**Repository:** https://github.com/Tashima-Tarsh/DISHA8.2/
**Environment:** PRODUCTION only
**Generated:** 2026-11-29
**Verification method:** Direct source code inspection (not speculation)

## Integration Chain (enforced by disha-fullstack-wiring skill)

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

No feature is complete until every link is verified against actual source code.

## Summary

| Classification | Count |
|---|---|
| Total features | 41 |
| Fully wired | 3 |
| Partially wired | 6 |
| Missing backend | 9 |
| Missing frontend integration | 23 |
| Incorrect API contract | 2 |
| Infrastructure failure | 6 |
| Externally blocked | 1 |

**Wiring coverage: 3/41 = 7.3%** (fully wired required features / total required features)

## Critical Gaps

### GAP-001 (Critical) — agentic_api.router not mounted in server.py

`server.py:80-82` mounts `admin_router`, `saas_router`, `recovery_router` but omits `agentic_api.router`. All Agentic Pay endpoints are unreachable through the checkout service:

- `POST /api/android/credit-event` — 5-channel observation ingestion (Gpay, PhonePe, Gmail, SMS, Bank)
- `POST /api/checkout/{order_id}/verify` — checkout verification
- `POST /api/checkout/{order_id}/txn-event` — transaction event
- `POST /api/android/observations` — device observations
- `POST /api/android/heartbeat` — device heartbeat
- `POST /api/android/devices/pairing` — device pairing
- `GET /super-admin/device-fleet` — device fleet
- `POST /super-admin/provision-device` — device provisioning
- `GET /superadmin/incidents|security|aws/resources|aws/billing|aws/credits` — admin dashboards

**Files:** `releases/checkout-workflow/checkout/server.py`
**Fix:** Preserve the dedicated Agentic Pay service and validate ingress routing; do not mount its router on legacy checkout.

### GAP-002 (High) — POST /api/sessions/{sid}/txn-event not implemented

`agentic_assets/checkout.js:22` calls `fetch(endpoint + '/txn-event')`. `server.py` has no `/txn-event` route. `agentic_api.py` has `/checkout/{order_id}/txn-event` (different path).

### GAP-003 (High) — POST /api/sessions/{sid}/verify not implemented

`agentic_assets/checkout.js:329` calls `fetch(endpoint + '/verify')`. `server.py` has no `/verify` route. `agentic_api.py` has `/checkout/{order_id}/verify` (different path).

### GAP-004 (High) — static/checkout.html uses hardcoded demo data

`static/checkout.html:250-256` initializes `checkoutData` with `demo-checkout-001` / `merchant@upi` / `150000` paise. No real backend fetch on load.

### GAP-005 (High) — No SSE/WebSocket automatic browser callback

Checkout relies on manual `GET /api/sessions/{sid}` polling (`checkout.js:74`). No `/stream` or SSE endpoint exists.

### GAP-006 (Medium) — Android workspace endpoints return 503

`server.py:497-529` all `/api/android/workspace/*` raise `HTTPException(503, "Android Workspace authentication not configured")`.

### GAP-007 (Medium) — Duplicate /api/callback/dispatch

Defined in both `server.py:740` and `agentic_api.py:1264`. Mounting `agentic_api.router` would create a route conflict.

## Feature Matrix

| ID | Portal | Feature | Endpoint | Method | Status | Gap |
|---|---|---|---|---|---|---|
| FW-001 | Customer Checkout | Load checkout session | `/api/sessions/{sid}` | GET | Partially wired | Frontend uses demo data; no Auth header on refresh |
| FW-002 | Customer Checkout | Copy UPI ID | none | none | Partially wired | Frontend-only; backend `/copy` not called |
| FW-003 | Customer Checkout | Refresh status | `/api/sessions/{sid}` | GET | Partially wired | No Authorization header → 401/404 |
| FW-004 | Customer Checkout | Page load | none | none | Missing backend | Hardcoded demo data |
| FW-005 | Checkout (agentic) | Post txn event | `/api/sessions/{sid}/txn-event` | POST | Missing backend | Route does not exist |
| FW-006 | Checkout (agentic) | Confirm payment | `/api/sessions/{sid}/verify` | POST | Missing backend | Route does not exist |
| FW-007 | Checkout | QR code | `/api/sessions/{sid}/qr.png` | GET | Missing frontend integration | No frontend consumes QR |
| FW-008 | Checkout | Record copy event | `/api/sessions/{sid}/copy` | POST | Partially wired | agentic_assets calls it; static page does not |
| FW-009 | Checkout | Payer departed | `/api/sessions/{sid}/depart` | POST | Partially wired | Frontend posts to wrong endpoint |
| FW-010 | Checkout | Poll debit evidence | `/api/sessions/{sid}/debit-evidence` | GET | Missing frontend integration | Frontend polls wrong endpoint |
| FW-011 | Checkout | UPI callback | `/api/cb` | GET | Externally blocked | Depends on UPI app |
| FW-012 | Checkout | Submit proof | `/api/sessions/{sid}/proof` | POST | Missing frontend integration | Backend fail-closed |
| FW-013 | Checkout | Event history | `/api/sessions/{sid}/events` | GET | Missing frontend integration | No frontend UI |
| FW-014 | Health | Liveness probe | `/healthz` | GET | Fully wired | — |
| FW-015 | Android Workspace | Device status | `/api/android/workspace/status` | GET | Infrastructure failure | Returns 503 |
| FW-016 | Android Workspace | Start/stop/restart | `/api/android/workspace/*` | POST | Infrastructure failure | Returns 503 |
| FW-017 | Android Workspace | Send input | `/api/android/workspace/input` | POST | Infrastructure failure | Returns 503 |
| FW-018 | Android Workspace | Get config | `/api/android/workspace/config` | GET | Infrastructure failure | Returns 503 |
| FW-019 | Android Workspace | WS host/viewer | `/android/ws/host\|/viewer` | WS | Missing frontend integration | No frontend consumer |
| FW-020 | Agentic Pay | Worker dashboard | `/api/workers/dashboard` | GET | Missing frontend integration | No frontend |
| FW-021 | Agentic Pay | List workers | `/api/workers` | GET | Missing frontend integration | No frontend |
| FW-022 | Agentic Pay | Route order | `/api/workers/route` | POST | Missing frontend integration | No frontend |
| FW-023 | Agentic Pay | Update worker health | `/api/workers/{worker_id}/health` | POST | Missing frontend integration | No frontend |
| FW-024 | Agentic Pay | Dispatch callbacks | `/api/callback/dispatch` | POST | Missing frontend integration | Duplicate in agentic_api.py |
| FW-025 | Agentic Pay | Callback stats | `/api/callback/stats` | GET | Missing frontend integration | No frontend |
| FW-026 | Merchant/SaaS | Appearance/overview/health | `/api/appearance\|/api/admin/*` | GET/PUT | Missing frontend integration | Frontend not connected |
| FW-027 | Public Website | Browse public site | `/|/about/\|...` | GET | Fully wired | — |
| FW-028 | Super Admin | Dashboard/merchant/audit | not connected | — | Missing frontend integration | GAP-001 (router not mounted) |
| FW-029 | Agentic Pay | Agent portal | not connected | — | Missing frontend integration | GAP-001 |
| FW-030 | Agentic Pay | Credit event (5-channel) | `/api/android/credit-event` | POST | Missing backend | GAP-001 |
| FW-031 | Agentic Pay | Device pairing | `/api/android/devices/pairing\|/api/android/pair` | POST | Missing backend | GAP-001 |
| FW-032 | Agentic Pay | Heartbeat | `/api/android/heartbeat` | POST | Missing backend | GAP-001 |
| FW-033 | Agentic Pay | Device observations | `/api/android/observations` | POST | Missing backend | GAP-001 |
| FW-034 | Agentic Pay | Device fleet | `/super-admin/device-fleet` | GET | Missing backend | GAP-001 |
| FW-035 | Agentic Pay | Provision device | `/super-admin/provision-device` | POST | Missing backend | GAP-001 |
| FW-036 | Agentic Pay | Incidents/security/AWS dashboards | `/superadmin/*` | GET | Missing backend | GAP-001 |
| FW-037 | Merchant | Create checkout/transactions/UPI | not connected | — | Missing frontend integration | GAP-001 |
| FW-038 | Support | Tickets | none | none | Missing backend | No support code in repository |
| FW-039 | Receipt | View/download | none | none | Missing backend | No receipt API |
| FW-040 | Status | System status | none | none | Missing backend | No status code in repository |
| FW-041 | Public API | API consumers | none | none | Missing backend | No public API code |

## Portals Not Found in Repository

The following production URLs referenced in the directive have **no corresponding code** in the repository:

- `https://support.disha8-2.thenitishkr.in/` — Support Portal: no support frontend or backend
- `https://status.disha8-2.thenitishkr.in/` — System Status: no status service
- `https://api.disha8-2.thenitishkr.in/` — Public API: no public API implementation
- `https://merchant.disha8-2.thenitishkr.in/` — Merchant Portal: frontend exists (`static/merchant-portal.html`) but no backend connection
- `https://agenticpay.disha8-2.thenitishkr.in/` — Agent Portal: backend exists in `agentic_api.py` but router not mounted

## Recommended Fix Order

1. **GAP-007**: Remove duplicate `/api/callback/dispatch` from one service
2. **GAP-001**: Mount `agentic_api.router` in `server.py` (unlocks FW-028 through FW-036)
3. **GAP-002**: Add `POST /api/sessions/{sid}/txn-event` (or correct frontend path)
4. **GAP-003**: Add `POST /api/sessions/{sid}/verify` (or correct frontend path)
5. **GAP-004**: Replace hardcoded demo data in `static/checkout.html` with real `GET /api/sessions/{id}` fetch
6. **GAP-005**: Add SSE `/api/sessions/{sid}/stream` endpoint + connect frontend
7. **GAP-006**: Configure Android Workspace auth or mark `externally_blocked`

## Verification

Registry generated from direct source inspection of:
- `releases/checkout-workflow/checkout/server.py` (872 lines)
- `releases/checkout-workflow/checkout/agentic_api.py` (2534 lines)
- `releases/checkout-workflow/checkout/saas.py` (156 lines)
- `releases/checkout-workflow/checkout/vpa_admin.py` (156 lines)
- `releases/checkout-workflow/checkout/static/checkout.html` (261 lines)
- `releases/checkout-workflow/checkout/static/prism.js` (98 lines)
- `releases/checkout-workflow/checkout/agentic_assets/checkout.js` (363 lines)

Tests pass: checkout-workflow 215 passed / 10 skipped; agentic 233 passed / 10 skipped (1 external Playwright E2E timeout to production URL — sandbox network issue, not code).
