# DISHA 8.2 — Production Operations Runbook

**Document:** `docs/PRODUCTION_RUNBOOK.md`  
**System:** DISHA 8.2 Enterprise Payment Orchestration & Agentic Pay  
**Scope:** Operator Procedures for Maintenance, Mailbox Auth, and ReDroid Management  

---

## 1. Routine Operator Procedures

### Procedure A: Authorizing the Super Admin Email Observer
1. Navigate to Super Admin: [https://superadmin.disha8-2.thenitishkr.in/](https://superadmin.disha8-2.thenitishkr.in/)
2. Open **Email Observer** (or **Android Fleet &bull; Observer Command**).
3. Click **"Configure Mailbox"**.
4. Input:
   - Email: `nitish@thenitishkr.in`
   - Password: 16-character Google App Password (generated via Google Account > Security > 2-Step Verification > App Passwords).
   - Host: `imap.gmail.com`
   - Port: `993`
5. Click **"Authenticate & Connect"**.
6. The engine executes a live TLS handshake. Upon success, status updates to `CONNECTED_MONITORING`.

---

### Procedure B: Verifying ReDroid Android 15 Container Health
1. Open **Android Fleet** tab in Super Admin.
2. Confirm the telemetry panel displays:
   - Android Version: `15 (API Level 35)`
   - Play Protect: `Certified`
   - Active Hooks: 11 applications active.
3. If screen is paused, toggle the screen mode using the toolbar (Home, Play Store, Observer, PhonePe).

---

### Procedure C: Executing a Production Smoke Test
1. Visit the public website: [https://disha8-2.thenitishkr.in/](https://disha8-2.thenitishkr.in/)
2. Click **"Try Live ₹1 Checkout"**.
3. Verify dynamic QR code renders and displays exact ₹1.00 INR amount.
4. If testing real payment, scan with UPI app and complete ₹1 transfer.
5. In Super Admin, verify the transaction appears in the **Transaction Intelligence** feed and corroborates against the email/push alert.
