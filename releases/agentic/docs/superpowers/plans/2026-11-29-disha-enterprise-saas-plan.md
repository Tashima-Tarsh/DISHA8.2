# DISHA 8.2 — Enterprise SaaS, Financial Intelligence & Agentic Operations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `writing-plans`, `ponytail`, `hi-fi-design`, `better-ui`, `threejs`, `api-design`, `python-patterns`, `authentication-authorization`, `android-kotlin-patterns`, and `test-driven-development`. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Consolidate and upgrade the DISHA 8.2 **Merchant Workspace** (`/merchant-portal`) and **Super Admin Intelligence Center** (`/owner-dashboard`) into a unified, warm-ivory/pearl-white enterprise financial SaaS backed by real FastAPI + PostgreSQL + Clerk + Android + n8n + read-only AWS telemetry, without touching the official public website (`/`).

**Architecture:** Preserve the existing React 18 + TypeScript + Vite + Tailwind CSS + React Three Fiber frontend (`checkout/frontend/`) and FastAPI + SQLAlchemy + PostgreSQL backend (`checkout/agentic_app.py`, `checkout/agentic_api.py`, `checkout/agentic_storage.py`, `checkout/agentic_owner_dashboard.py`), plus `recovery-agent/` Android Kotlin app and host agent. Use Clerk RS256 JWT authentication (`checkout/clerk_jwt.py`) with strict server-side tenant isolation.

**Tech Stack:** React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui + Radix UI, Framer Motion, `@react-three/fiber` + `@react-three/drei`, TanStack Table, TanStack Query, Apache ECharts, Lucide, Clerk, FastAPI, PostgreSQL, OpenTelemetry.

---

## Global Constraints

- **Official public website untouched:** Do NOT modify `Home.tsx`, `CinematicExperience.tsx`, `PhilosophySection.tsx`, `OwnershipSection.tsx`, `EconomicsSection.tsx`, `IntelligenceSection.tsx`, `EnterpriseEnvironment.tsx`, `CommercialApproach.tsx`, `VisionFooter.tsx`, or `Navbar.tsx`.
- **SaaS Design System (Section 4):** Warm ivory (`#FAF8F4`) and pearl-white (`#FFFFFF`) surfaces, emerald (`#065F46` / `#08785C`) and graphite (`#1C2120` / `#525B58`) accents, subtle champagne gradients, `Manrope` + `Plus Jakarta Sans` + `Inter`, tabular numerals (`font-variant-numeric: tabular-nums`), Indian rupee digit grouping (`en-IN`). Avoid navy-blue themes and excessive dark SaaS backgrounds.
- **No fabricated metrics:** Every financial amount, order state, device state, agent state, n8n execution, and AWS metric must originate from real backend APIs or be explicitly labeled `Unavailable` / `Not connected`.
- **Security & Policy boundaries (`recovery-agent/config/policy.json`):** `owner_handles_login`, `owner_handles_sim_registration`, `owner_handles_payment_authorization`, `no_credential_access`, `no_autonomous_payment_initiation`, `financially_verified_required`, `observation_alone_insufficient`. Never auto-deploy or auto-merge to production.
- **GitHub & AWS safety:** Work on a dedicated feature branch and open a consolidated PR after all tests pass. Do not modify live AWS production services or provision billable resources without explicit authorization.

---

## 1. Audited Architecture Map (Verified from Local Repo)

### Backend (`checkout/`)
- `checkout/agentic_app.py`: FastAPI entrypoint (`app`), CORS middleware, security headers, lifespan (`make_engine`, `initialize`, `ensure_schema`, `n8n` dispatcher), routers: `router` (`agentic_api.py`), `login_router` (`agentic_login.py`), `vision_router`, `live_vision_router`, `test_checkout_router`, `owner_dashboard_router` (`agentic_owner_dashboard.py`), `onboarding_router` (`agentic_onboarding.py`), `merchant_auth_router` (`merchant_auth.py`).
- `checkout/agentic_api.py`: 48 `@router.*` endpoints covering:
  - Owner/Merchant CRUD (`/owner/merchants`, `/accounts`, `/accounts/import`, `/orders`, `/agents`)
  - Checkout & Settlement (`/checkout/{order_id}`, `/verify`, `/device-evidence`, `/txn-event`, `CHECKOUT_TTL_SECONDS = 120`)
  - Android Pairing, Heartbeat & Observation (`/android/devices/pairing`, `/android/devices`, `/android/pair`, `/android/device/status`, `/android/heartbeat`, `/android/observations`, `/android/credit-event`, `/android/register-upi`, `/android/daily-limit`, `/android/refund`, `/android/device-login`)
  - P2P/P2M Adaptive UPI Routing & 15-Worker Dispatch (`/android/upi-route`, `/android/upi-result`, `/android/upi-pool`, `/android/daily-report`, `/android/upi-master-ledger`, `/android/auto-checkout`, `/android/worker-dispatch`, `/android/worker-result`, `/android/automation-config`)
  - Super Admin Fleet & Telemetry (`/super-admin/device-fleet`, `/super-admin/provision-device`, `/superadmin/overview`, `/superadmin/incidents`, `/superadmin/security`, `/superadmin/aws/resources`, `/superadmin/aws/billing`, `/superadmin/aws/credits`)
- `checkout/agentic_storage.py`: SQLAlchemy Core tables (`ap_merchants`, `ap_subscriptions`, `ap_daily_issuance`, `ap_accounts`, `ap_agent_sessions`, `ap_orders`, `ap_devices`, `ap_device_credentials`, `ap_device_observations`, `ap_workers`, `ap_device_upi_apps`, `ap_automation_config`, `ap_auto_checkout`, `ap_upi_ledger`, `ap_upi_health`, `ap_upi_rotation_log`, `ap_credit_events`, `ap_audit`, etc.).
- `checkout/clerk_jwt.py`: RS256 Clerk JWKS verifier using stdlib `urllib.request` + `cryptography`.

### Android & Recovery Agent (`recovery-agent/`)
- `recovery-agent/android/app/src/main/java/com/agentic/pay/connectivitytest/`: 21 Kotlin files (`MainActivity.kt`, `SetupActivity.kt`, `PairingActivity.kt`, `RegisterUpiActivity.kt`, `UPIAppActivity.kt`, `WorkerService.kt`, `HeartbeatService.kt`, `UpiPaymentObserver.kt`, `ApiClient.kt`, `CredentialStore.kt`, `DeviceKeyStore.kt`, `DeviceConfig.kt`, `CheckoutActivity.kt`, `DailyReportActivity.kt`, `UpiPoolActivity.kt`, `WorkerActivity.kt`, `RefundActivity.kt`, `ObservationActivity.kt`, `RootUtil.kt`, `BootReceiver.kt`, `HeartbeatWorker.kt`).
- `recovery-agent/host_agent.py`: Windows ADB + `scrcpy` + `ffmpeg` WebSocket screen streamer for `AgenticMobile0001`.
- `recovery-agent/config/policy.json` & `upstreams.json`: Policy flags & 6 upstream refs (all `not_cloned`; `paperclip` and `openclaw` adapters are pure data mappers).
- `recovery-agent/n8n/agentic-mobile-observation.json`: Importable n8n workflow.

### Frontend (`checkout/frontend/`)
- Currently installed in `package.json`: React 18.2, TypeScript 5.2, Vite 5.0, Tailwind 3.3.5, `@clerk/react` 6.19.7, `@react-three/fiber` 8.15, `@react-three/drei` 9.88, `three` 0.160, `framer-motion` 10.16, `lucide-react` 1.83, `react-router-dom` 6.20.
- Not yet installed (needed from Section 3): `@tanstack/react-table`, `@tanstack/react-query`, `echarts`, `echarts-for-react` (or lightweight wrapper), `@radix-ui/react-dialog`, `@radix-ui/react-tabs`, `@radix-ui/react-select`.

---

## 2. Upstream Reference & License Compatibility Matrix

| Reference | License | Reusable Patterns / Components | Integration Boundary |
|---|---|---|---|
| **Hyperswitch Control Center** (`juspay/hyperswitch-control-center`) | Apache-2.0 | Transaction drill-down, multi-filter ledger tables, reconciliation exception views | Pattern reference only; keep DISHA payment engine |
| **Shadcn Fintech** (`abderrahimghazali/shadcn-fintech`) | MIT | KPI layout, financial tables, responsive shell | Adapt to Warm Ivory / Emerald DISHA palette |
| **DeviceFarmer STF** (`DeviceFarmer/stf`) | Apache-2.0 | Browser device viewport, ADB control bridge, session state & redaction | Integrate via `host_agent.py` WebSocket + sensitive-screen redaction |
| **MDMesh** (`MDMesh-app/MDMesh`) | MIT / Apache-2.0 | Device enrollment, app inventory vs DB separation, heartbeat/battery/network | Map to `ap_devices` + `ap_device_upi_apps` |
| **Paperclip / OpenClaw / Agency Agents / MobileRun** | MIT / Apache-2.0 | Org tree, role assignment, heartbeat & escalation UX | Local adapters only (`not_cloned`); label synthetic vs live runtime |
| **n8n-observability / n8n-ops** | MIT | Execution history, latency, failure rates | Read-only n8n management API proxy (redact payloads) |
| **SigNoz / OpenTelemetry** | Apache-2.0 / MIT | Latency, error rates, trace IDs | OpenTelemetry instrumentation + read-only `/superadmin/*` telemetry |
| **Formance Ledger** | Apache-2.0 | Double-entry semantics (debit/credit, running balance, immutable refs) | Keep `ap_upi_ledger` / `ap_orders` schema; add ledger query endpoints |

---

## 3. Phased Execution Plan

### Phase 1: Design System, Shared API Client & Dependencies
- [ ] Create feature branch `feat/disha-enterprise-saas` from `main`.
- [ ] Install `@tanstack/react-table`, `@tanstack/react-query`, `echarts`, `@radix-ui/react-tabs`, `@radix-ui/react-dialog` in `checkout/frontend`.
- [ ] Add `Manrope`, `Plus Jakarta Sans`, `Inter` fonts and warm ivory/pearl-white/emerald/graphite DISHA SaaS tokens (`--disha-ivory: #FAF8F4`, `--disha-pearl: #FFFFFF`, `--disha-emerald: #065F46`, `--disha-graphite: #1C2120`, tabular numerals, INR formatter `formatINR`) in `checkout/frontend/src/lib/format.ts` and `src/styles/disha-saas.css`.
- [ ] Build shared typed API client (`src/lib/api.ts`) using Clerk `getToken()` with automatic `401`/`403`/`503` handling and TanStack Query provider.
- [ ] Build lightweight 3D infrastructure/device topology component (`src/components/saas/TopologyCanvas.tsx`) using `@react-three/fiber` + `@react-three/drei` (toggleable, non-intrusive).

### Phase 2: Backend Financial Ledger, Observability & Tenant-Isolation APIs
- [ ] Audit and enforce strict tenant isolation (`merchant_id` scoping) across all `/api/*` merchant endpoints; verify Super Admin endpoints reject merchant JWTs (`403`).
- [ ] Add/verify Merchant Overview summary endpoint (`GET /api/merchant/overview` — collections, verified, pending, failed, reversed, exceptions, UPI count, device status) derived strictly from `ap_orders`, `ap_accounts`, `ap_devices`, `ap_settlement_states`.
- [ ] Add/verify Merchant Ledger endpoint (`GET /api/merchant/ledger` — opening/closing balance, debit/credit, reference, running balance, evidence & reconciliation state).
- [ ] Add read-only n8n proxy (`GET /api/superadmin/n8n/workflows`, `/executions`) with payload redaction, and read-only AWS/API OpenTelemetry summary (`GET /api/superadmin/api-metrics`) returning real telemetry or explicit `available: false` when unconfigured.
- [ ] Write pytest suite covering tenant isolation, ledger math, device authorization, and redacted n8n/AWS responses.

### Phase 3: DISHA 8.2 Merchant Workspace (`/merchant-portal`)
- [ ] Build warm-ivory/pearl-white shell (`MerchantLayout`) with responsive sidebar + Clerk `UserButton`.
- [ ] Implement **Financial Overview** (real KPIs, ECharts daily/monthly collection chart, date/account filters, CSV export).
- [ ] Implement **Payment Center** (checkout creation, 120s active sessions, observations separate from verification, receipts, refunds, exception investigation).
- [ ] Implement **Merchant Ledger** (TanStack Table with running balance, debit/credit, evidence status, audit history).
- [ ] Implement **UPI Account Management** (masked mobile, bank details, device assignment, verified app status, CSV import/export).
- [ ] Implement **Android Mobile Workspace** (authorized device stream viewport via `host_agent.py` WebSocket when connected, sensitive-screen pause/redaction toggle, battery/network/heartbeat/SIM/eSIM status, real app inventory vs DB state).
- [ ] Implement **Merchant Agent Workspace** (pause/resume observation controls, heartbeat, audit events) & **Merchant Support** (tickets, incident history, preferences).

### Phase 4: DISHA 8.2 Super Admin Intelligence Center (`/owner-dashboard`)
- [ ] Build warm-ivory/pearl-white Super Admin shell (`SuperAdminLayout`) guarded by Super Admin Clerk role.
- [ ] Implement **Executive Intelligence** (real platform KPIs, ECharts volume/error trends, optional 3D TopologyCanvas).
- [ ] Implement **Merchant Administration** (onboarding, lifecycle, plans, device bindings, audit history).
- [ ] Implement **Android Fleet Intelligence** (individual device profiles distinguishing physical vs emulator, real app inventory, troubleshooting workspace).
- [ ] Implement **Agent Intelligence Center** (Paperclip-inspired org tree clearly separating live vs local adapter vs `not_cloned` upstream).
- [ ] Implement **n8n Orchestration Center**, **AWS Infrastructure Intelligence** (dependency map + real CloudWatch/ECS/RDS telemetry or `Unavailable`), **Central Financial Intelligence**, **API Intelligence** (searchable contract explorer + latency/errors), and **Security Intelligence** (auth events, replay detection, revoked credentials).

### Phase 5: Validation, Cleanup & Pull Request
- [ ] Run `pytest` (backend + tenant isolation + API contracts), `npm run build` + `tsc --noEmit` (frontend), and responsive viewport checks.
- [ ] Remove dead/duplicated dashboard code (`portal.html` unused duplicates if safe, without breaking existing checkout/receipt routes).
- [ ] Commit validated changes on `feat/disha-enterprise-saas` and open a consolidated Pull Request (no auto-merge, no unauthorized AWS production deploy).
