# DISHA 8.2 — Existing UPI Routing, Account Management & Ledger Integration Plan

**Goal:** Consolidate and harden the existing UPI account registry (`ap_accounts`, `vpa_routes`), adaptive health & rotation engine (`ap_upi_health`, `ap_upi_rotation_log`), Excel/CSV import (`checkout/vpa_admin.py`), Android device/worker bindings (`ap_devices`, `ap_workers`, `ap_device_upi_apps`), and authoritative ledger (`ap_orders`, `ap_amount_reservations`, `ap_settlement_states`, `ap_credit_events`), and expose them in a unified **UPI Account Intelligence** workspace inside both the Merchant and Super Admin portals.

**Safety Constraints:**
- Do **not** create a duplicate routing engine or another financial database.
- Do **not** modify AWS production, the official website (`/`), or existing production data.
- Implement and validate in GitHub on a dedicated branch (`feat/upi-routing-ledger-intel`) before requesting production deployment authorization.

---

## 1. Audit Findings from Primary Source Files

### Existing Tables & Modules
- **`checkout/agentic_storage.py`:** `ap_accounts` (VPA, bank, holder, encrypted account/mobile, `last4`, `account_type`, `mcc`), `ap_daily_issuance` (P2P ₹70,000/day aggregate cap), `ap_amount_reservations`, `ap_orders`, `ap_settlement_states`, `ap_upi_health` (cooldown, daily count/volume, rapid-fire, penalty, blacklist, success/failure counts), `ap_upi_rotation_log` (audit trail with `correlation_id`), `ap_upi_ledger`, `ap_workers`, `ap_device_upi_apps`, `ap_credit_events`.
- **`checkout/vpa_admin.py` & `docs/mobile-vpa-v03.md`:** IP-allowlisted (`PDEP_ADMIN_IP_ALLOWLIST` + `PDEP_ADMIN_TOKEN`) CSV/XLSX import (`openpyxl` with `=` formula-injection guard, max 500 rows / 1 MB), enforcing `MCC` prohibited for `P2P` and optional 4-digit for `P2M`.

### Identified Gaps & Compliance Risks to Fix
1. **Aggregate P2P Limit Enforcement:** `_select_best_upi()` (`agentic_api.py:1490`) checks per-VPA `UPI_DAILY_TXN_LIMIT` and `UPI_DAILY_VOLUME_LIMIT`, but does **not** check the merchant/mobile aggregate P2P daily limit (`ap_daily_issuance` / ₹70,000 cap) before selecting a route. Rotation must **never** circumvent aggregate limits.
2. **Concurrency Control:** `_select_best_upi()` performs an unlocked `SELECT` on `ap_upi_health`; on PostgreSQL under concurrent traffic, it needs row-level locking (`with_for_update(skip_locked=True)` on PostgreSQL) inside the transaction so two concurrent checkouts don't race on the same cooldown/volume slot.
3. **Immutable QR Binding:** `orders.account_id` + `ap_amount_reservations` already lock the receiving VPA before QR display; `/android/upi-route` and `/android/auto-checkout` must likewise bind `order_id` + `account_id` immutably before returning any checkout path.
4. **Separated Volume Metrics:** Frontend & backend must clearly separate:
   - *Attempted* order volume (`ap_orders` created)
   - *Observed* credit events (`ap_credit_events` / `ap_device_observations`)
   - *Pending verification* (`AWAITING_PAYMENT` / `PENDING`)
   - *Genuinely verified collections* (`PAID` + `settlement.satisfied === true` + `evidence_consumption`)
5. **Unified UI Visibility:** Neither `MerchantPortal.tsx` nor `OwnerDashboard.tsx` currently surfaces `ap_upi_health` or `ap_upi_rotation_log` or Excel `.xlsx` import.

---

## 2. Phased Implementation Plan

### Phase 1: Backend Routing Hardening & Tenant-Isolated Intelligence APIs
- [ ] Add `GET /api/merchant/upi-intelligence` (`Merchant` scoped): returns each registered UPI account joined with its `ap_upi_health` metrics (cooldown, daily count/volume, rapid-fire, penalty, blacklisted, success rate), assigned device/worker state, and recent `ap_upi_rotation_log` decisions.
- [ ] Add `GET /api/superadmin/upi-intelligence` (`require_owner` guarded): platform-wide view of `ap_accounts`, `ap_upi_health`, `ap_upi_rotation_log`, and `vpa_routes` with merchant drill-down.
- [ ] Harden `_select_best_upi()` in `checkout/agentic_api.py`:
  - Enforce aggregate P2P daily cap (`DAILY_COLLECTION_LIMIT_PAISE = 7000000`) when `mode == "P2P"` (never use rotation to bypass aggregate limits).
  - Add PostgreSQL `with_for_update(skip_locked=True)` guard when dialect is `postgresql`.
  - Enforce `MCC` rules (`P2M` allows 4-digit MCC; `P2P` prohibits MCC) consistently in `/api/accounts` and `/api/accounts/import`.
- [ ] Add Excel `.xlsx` import support (reusing `vpa_admin.py` formula-injection guard) to merchant-authorized `/api/accounts/import` while preserving `vpa_admin.py` IP-allowlisted admin import.

### Phase 2: Unified UPI Account Intelligence UI (Merchant & Super Admin)
- [ ] Add **UPI Account Intelligence** section in `MerchantPortal.tsx` (`upi` tab):
  - Health badges (Healthy / Cooldown / Penalized / Blacklisted), daily txn count & volume bars, success rate, device/worker assignment, and routing audit log table (`ap_upi_rotation_log`).
  - Separated summary strip: Attempted Volume vs. Observed Credits vs. Pending Verification vs. Verified Collections.
  - Excel (`.xlsx`) & CSV import with validation feedback.
- [ ] Add **UPI & Routing Intelligence** tab in `OwnerDashboard.tsx`:
  - Platform-wide VPA health, blacklist/penalty visibility, routing audit log, and P2P/P2M limit compliance status.

### Phase 3: Validation & PR
- [ ] Write `checkout/tests/test_upi_routing_and_ledger_intel.py` testing:
  - Aggregate P2P ₹70,000 limit enforcement across multiple rotating VPAs.
  - Immutable VPA binding per checkout order.
  - Separated Attempted vs. Observed vs. Pending vs. Verified totals.
  - Tenant isolation on `/api/merchant/upi-intelligence` and RBAC (`403`) on `/api/superadmin/upi-intelligence`.
  - Excel formula-injection rejection (`=CMD...`).
- [ ] Run `pytest` + `npm run build`, commit on `feat/upi-routing-ledger-intel`, and push for review without touching AWS production.
