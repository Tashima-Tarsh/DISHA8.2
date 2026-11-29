# DISHA 8.2 — Live ₹1 Checkout & Evidence Corroboration Protocol

**Document:** `docs/CHECKOUT_EVIDENCE_PROTOCOL.md`  
**System:** DISHA 8.2 Enterprise Payment Orchestration & Agentic Pay  
**Fixed Amount:** ₹1.00 INR Demonstration Payment  

---

## 1. End-to-End Payment Verification Workflow

```
Customer Clicks "Try Live ₹1 Checkout"
              │
              ▼
Backend Allocates Session (`POST /api/public/live-one-rupee-checkout`)
• Fixed Amount: 100 paise (₹1.00 INR)
• Dynamic Receiving VPA fetched securely from backend configuration
• Unique Transaction Reference (HMAC-SHA256 digest `TR_KEY`)
              │
              ├───────────────────────────────────────────┐
              ▼                                           ▼
      Dynamic SVG QR Code                         Mobile Deep Link
   (Desktop / Tablet Scanner)                    (`upi://pay?pa=...`)
              │                                           │
              └─────────────────────┬─────────────────────┘
                                    │
                                    ▼
Customer Completes ₹1 Transfer in UPI Application
                                    │
                                    ▼
Checkout Status: `PENDING_VERIFICATION`
                                    │
      ┌─────────────────────────────┴─────────────────────────────┐
      ▼                                                           ▼
Channel A: ReDroid Observer                                Channel B: Mailbox Observer
• Intercepts PSP / Bank Push Notification                   • Ingests Bank Credit Email
• Extracts Amount & Origin App                              • Extracts 12-digit UTR/RRN
      │                                                           │
      └─────────────────────────────┬─────────────────────────────┘
                                    │
                                    ▼
[ Corroboration Matching Engine ]
Evaluates: $\text{Amount (100 paise)} \land \text{Receiving VPA} \land \text{UTR} \land \Delta t < 600\text{s}$
State Advances: `EVIDENCE_MATCHED` ➔ `FINANCIALLY_VERIFIED`
                                    │
              ┌─────────────────────┴─────────────────────┐
              ▼                                           ▼
[ Customer Receipt UI ]                     [ Super Admin Audit Timeline ]
• Green 3D Receipt Screen                   • Immutable Event Log
• Displays Verified UTR                     • Dual-Source Confidence (99.9%)
```

---

## 2. 9-State Transaction Lifecycle State Machine

1. **`CREATED`**: Checkout session allocated with unique HMAC reference.
2. **`PAYMENT_INITIATED`**: Customer clicked `upi://pay` or rendered QR code.
3. **`PENDING_VERIFICATION`**: Customer returned from UPI app; awaiting corroboration.
4. **`EMAIL_OBSERVED`**: Authorized email ingested bank credit alert.
5. **`ANDROID_OBSERVED`**: Cloud ReDroid container intercepted push notification.
6. **`EVIDENCE_MATCHED`**: Amount, VPA, and UTR matched across both observation streams.
7. **`FINANCIALLY_VERIFIED`**: Dual-source policy satisfied; double-entry journal recorded.
8. **`EVIDENCE_CONFLICT`**: Amount or VPA mismatch detected; manual review flagged.
9. **`EXPIRED` / `FAILED`**: Session timed out ($>600\text{s}$) without valid payment evidence.
