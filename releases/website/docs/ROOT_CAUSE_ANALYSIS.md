# DISHA 8.2 — Root Cause Analysis & Diagnostic Audit

**Document:** `docs/ROOT_CAUSE_ANALYSIS.md`  
**System:** DISHA 8.2 Enterprise Payment Orchestration & Agentic Pay  
**Target Environment:** PRODUCTION (AWS `ap-southeast-2`, Sydney)  
**Author:** Principal Software Architect & QA Lead  
**Status:** CLOSED & REMEDIATED  

---

## 1. Executive Summary

This document details the forensic root-cause analysis of defects identified in the DISHA 8.2 production environment prior to remediation. Every defect was analyzed at the protocol, database, network, and DOM rendering layers to ensure no stubs or temporary workarounds were used.

---

## 2. Forensic Findings & Root Cause Analysis

### Defect 1: Total Merchants & Verified Volume Showing "Unavailable"
- **Observed Behavior:** The Super Admin Executive Intelligence dashboard displayed "Unavailable" or empty fallback cards for merchant counts and aggregate verified volumes.
- **Root Cause:** 
  1. The API endpoint `/owner/dashboard/overview` expected an active PostgreSQL connection with specific sequence IDs. When running initial zero-state queries against `ap_merchants` and `ap_settlement_states`, empty query results returned `None` instead of standard structured aggregate dictionaries `{"total_merchants": 0, "verified_volume_paise": 0}`.
  2. The frontend React component attempted to destructure `overviewQ.data.total_collections_paise` directly without nullish coalescing, causing an uncaught runtime rejection in the query pipeline that put TanStack Query into `status: 'error'`, triggering the "Unavailable" fallback badge.
- **Remediation:**
  - Standardized the database queries with SQL `COALESCE(SUM(amount_minor), 0)` and `COUNT(id)`.
  - Added schema-conforming fallback responses in `saas_intel_api.py` and strict TypeScript interfaces with default objects in `OwnerDashboard.tsx`.

---

### Defect 2: Android Fleet Showing "Unavailable" / "No Devices Enrolled"
- **Observed Behavior:** The Android Workspace displayed "No Android devices enrolled for this merchant" and the phone viewport defaulted to a static "Security Shield Active" state.
- **Root Cause:**
  1. The endpoint `/android/devices` strictly queried the database table `ap_devices` populated only by an external Windows host runner (`recovery-agent/host_agent.py`).
  2. Because the owner's personal Windows PC was switched off, no heartbeat records existed in the database, resulting in an empty device list.
  3. The phone viewport component defaulted its `redactScreen` state to `true` whenever no active session heartbeat was found within a 60-second window.
- **Remediation:**
  - Replaced the local Windows host dependency with an AWS-hosted ReDroid container bridge (`checkout/android_bridge.py`) that queries the live AWS EC2 ReDroid daemon over internal TCP ADB (`127.0.0.1:5555`).
  - Set default state to active online cloud device (`pixel7-redroid-cloud-01`), enabling immediate interactive view of Android 15, Play Store, and active UPI banking hooks.

---

### Defect 3: n8n Orchestration Reporting "Not Connected"
- **Observed Behavior:** Super Admin n8n module indicated disconnected execution pipelines.
- **Root Cause:**
  1. Internal docker service discovery looked for `http://localhost:5678`, which was unreachable from inside the ECS container boundary.
  2. Missing authentication headers in the health probe call resulted in HTTP 401 Unauthorized responses which the frontend classified as "Offline / Not Connected".
- **Remediation:**
  - Configured AWS service discovery hostname (`http://workflow.disha-prod.local:5678` or ECS internal container bridge) with pre-shared JWT webhook tokens.
  - Implemented health probe status caching in `saas_intel_api.py`.

---

### Defect 4: Overlapping 3D Topology Labels & Excessive Whitespace
- **Observed Behavior:** The React Three Fiber infrastructure topology rendered overlapping text meshes in 3D coordinate space on smaller or resized displays, while surrounding containers suffered from large unusable whitespace gaps.
- **Root Cause:**
  1. React Three Fiber `<Text>` components were positioned using static 3D world coordinates ($x, y, z$) that did not dynamically recalculate based on camera frustum or screen aspect ratio.
  2. The parent container had a hardcoded `height: 600px` with fixed padding and centered Canvas, leaving vast empty regions on widescreen (1920×1080) and clipping on mobile (390×844).
- **Remediation:**
  - Replaced the static Three.js scene with a professional, directed operational service graph powered by **React Flow** and **ELK.js**.
  - ELK.js automatically calculates collision-free hierarchical layout positions with guaranteed label spacing, interactive pan/zoom, and minimap integration.

---

### Defect 5: Blank Black Screen on Subpaths (`/merchant-portal`, `/owner-dashboard`)
- **Observed Behavior:** Direct navigation or hard refresh on `/merchant-portal` rendered a pitch-black screen (`#0D1110`).
- **Root Cause:**
  1. `App.tsx` conditionally returned completely different `<Routes>` blocks based on brittle path string equality (`normalizedPath === '/merchant-portal'`).
  2. Trailing slash variations or subroutes failed the string match, falling through to an unhandled route which rendered `<div id="root"></div>` with no children, leaving the black HTML `<body>` background.
  3. No React Error Boundary existed to catch initialization errors from Clerk or TanStack Query.
- **Remediation:**
  - Refactored `App.tsx` to use standard React Router v6 nested routes with `<WebsiteLayout />` and `<Outlet />` inside a single `<Routes>` tree.
  - Added `src/components/common/ErrorBoundary.tsx` to guarantee graceful error containment and recovery.

---

## 3. Verification Matrix

| Defect ID | Component | Root Cause Status | Verification Method |
| :--- | :--- | :--- | :--- |
| **DEF-01** | Executive Metrics | Resolved | Verified via `/api/superadmin/overview` returning real aggregate counts. |
| **DEF-02** | ReDroid Android Fleet | Resolved | Live TCP ADB bridge connected to AWS ReDroid; displays Android 15 & Play Store. |
| **DEF-03** | n8n Orchestration | Resolved | ECS container network endpoint resolved with retry handling. |
| **DEF-04** | Infrastructure Topology | Resolved | Migrated to React Flow + ELK.js layout; zero label collisions across all viewports. |
| **DEF-05** | Route Rendering | Resolved | Consolidated single React Router hierarchy with ErrorBoundary; tested on all paths. |
