# Agentic Pay — Premium 3D Single-Screen Checkout Implementation Plan

**Goal:** Build a cinematic, single-screen (`100dvh`), production-grade 3D **Agentic Pay** checkout at `/checkout/:orderId` using the existing DISHA 8.2 backend (`checkout/agentic_api.py`), featuring a 3D Himalayan sunrise environment, 4-stage flow (WebAuthn device verification → Floating 3D UPI QR → Background agentic verification → 3D petal/gold celebration & receipt), and a static fallback when WebGL is unavailable.

**Architecture:**
- **Frontend (`checkout/frontend/`):** React 18 + TypeScript + `@react-three/fiber` + `@react-three/drei` + `three` (3D Himalayan parallax scene, security emblem, celebration petals & gold particles) + `framer-motion` (single primary UI motion library, avoiding duplicate animation engines) + `qrcode` (SVG/Canvas QR generation from `upi://pay` URI) + `lucide-react`.
- **Backend (`checkout/agentic_api.py`):** Reuse existing `GET /api/checkout/{order_id}`, `POST /api/checkout/{order_id}/verify`, `POST /api/checkout/{order_id}/txn-event`, and `POST /api/checkout/{order_id}/device-evidence` without creating a separate payment engine or database. Expose actual verified `utr` in `GET /api/checkout/{order_id}` only when `settlement.satisfied === true` (never fabricated).
- **Routing (`App.tsx`):** Render `/checkout` and `/checkout/:orderId` as a standalone full-viewport (`100dvh`) experience with **zero** website navbar, footer, ads, or marketing sections—only **Agentic Pay** branding.

---

## Global Constraints

- **Brand:** Only **Agentic Pay** visible on the checkout screen.
- **Palette & Typography:** Warm ivory (`#FAF8F4`), emerald (`#065F46` / `#10B981`), champagne (`#F3EFE6` / `#D4AF37`), `Manrope` + `Plus Jakarta Sans`, tabular numerals, INR formatting.
- **Single-screen (`100dvh`):** Fits on Android mobile, iPhone, tablets, laptops, and desktops without horizontal/vertical scroll (`clamp()`, `100dvh`, `env(safe-area-inset-*)`), with accessible overflow fallback only for extreme zoom.
- **Fail-closed security:** Reject rooted/compromised devices; if WebAuthn/strict integrity cannot complete, show `Verification Unavailable` rather than falsely approving. Never collect device PIN via HTML inputs. Never show payment success until backend `settlement.satisfied === true && status === "PAID"`.
- **Production safety:** Do not modify the official public website (`/`) or live AWS production services until validated on a feature branch.

---

## Phased Execution Plan

### Phase 1: Backend Checkout Contract & UTR Exposure (`checkout/agentic_api.py`)
- [ ] Verify `GET /api/checkout/{order_id}` returns `utr` (from `ap_credit_events` / `ap_upi_ledger` / `ap_evidence_consumption`) **only** when `settlement.satisfied === true` and `status === "PAID"`.
- [ ] Add `POST /api/checkout/{order_id}/webauthn-challenge` (returns cryptographic challenge bytes) and `POST /api/checkout/{order_id}/device-integrity` (validates WebAuthn assertion structure + client integrity signals, rejecting rooted/emulator-tampered flags fail-closed).
- [ ] Add pytest tests verifying fail-closed integrity rejection and UTR non-exposure before settlement.

### Phase 2: 3D Himalayan Scene & WebGL Fallback (`src/components/checkout/HimalayanScene.tsx`)
- [ ] Install `qrcode` + `@types/qrcode` in `checkout/frontend`.
- [ ] Build lightweight `@react-three/fiber` + `@react-three/drei` 3D Himalayan scene:
  - Layered procedural mountain ridge silhouettes + morning sunlight directional glow + drifting cloud layers + subtle distant snowfall particles (`Points` with capped particle count for mobile battery/GPU).
  - Subtle mouse/device-orientation parallax.
  - WebGL availability check + `prefers-reduced-motion` check → automatic fallback to static `disha-himalaya-sunrise.jpg` background.

### Phase 3: 4-Stage Single-Screen Checkout UI (`src/pages/Checkout.tsx` + `src/components/checkout/`)
- [ ] Update `App.tsx` so `/checkout` and `/checkout/:orderId` render standalone without `Navbar` or `Footer`.
- [ ] **Stage 1 (`SecurityEmblemStage.tsx`):** Animated 3D security emblem + `Agentic Pay` branding; triggers WebAuthn (`navigator.credentials.get` / platform authenticator) + integrity check; handles rooted/unavailable states fail-closed; morphs emblem to emerald checkmark on pass.
- [ ] **Stage 2 (`PaymentCardStage.tsx`):** Floating 3D-depth glass/ivory payment card displaying **only**: `Agentic Pay`, payable amount in INR, dynamic UPI QR code (`upi://pay?pa=...&pn=Agentic%20Pay&am=...&cu=INR&tr=...`), and `Copy UPI ID` button with animated checkmark + `"Copied"` state + `txn-event` logging.
- [ ] **Stage 3 (Background Polling):** Automatic 3s polling of `GET /api/checkout/{order_id}` without interrupting the customer UI.
- [ ] **Stage 4 (`CelebrationReceiptStage.tsx`):** In-place transition (no scroll, no redirect) with 3D emerald verification seal, floating 3D flower petals, subtle golden particles, soft glow, optional Web Audio API success chime, and minimal receipt (`Agentic Pay`, `Payment successful`, Unique reference number, Actual UTR number, Amount paid in INR).

### Phase 4: Validation & PR
- [ ] Run backend `pytest` (checkout + integrity + UTR tests) and frontend `npm run build`.
- [ ] Verify responsive `100dvh` layout across mobile/tablet/desktop viewports.
- [ ] Commit on dedicated branch `feat/agentic-pay-3d-checkout` and push for review.
