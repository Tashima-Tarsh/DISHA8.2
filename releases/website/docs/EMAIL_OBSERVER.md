# DISHA 8.2 — Upstream Email Observer Architecture

**Document:** `docs/EMAIL_OBSERVER.md`  
**System:** DISHA 8.2 Enterprise Payment Orchestration & Agentic Pay  
**Security Standard:** TLS 1.3 / OAuth 2.0 Read-Only Mailbox Ingestion  

---

## 1. Overview & Security Policy

The DISHA 8.2 Email Observer allows the platform owner to authorize their real Google / IMAP mailbox to capture payment credit notifications from Indian banks and payment service providers.

### Strict Non-Custodial Security Rules:
1. **Zero Master Password Collection:** Master Google account passwords are never accepted, requested, or stored.
2. **Authorized Modes:**
   - **Google OAuth 2.0:** Read-only access strictly limited to `https://www.googleapis.com/auth/gmail.readonly`.
   - **IMAP App Password:** 16-character application-specific password generated via Google 2-Step Verification.
3. **Encrypted Token Storage:** All refresh tokens and App Passwords are encrypted at rest using AES-256-GCM envelope encryption.
4. **Tenant Isolation:** Mailbox data is restricted exclusively to the platform owner in Super Admin. Private email bodies are never exposed to merchants or customers.

---

## 2. Ingestion & RFC 822 Parsing Pipeline

```
[ Gmail / Bank Alert ] ➔ [ TLS 1.3 Handshake ] ➔ [ imaplib.IMAP4_SSL:993 ]
                                                           │
                                                           ▼
[ Regex Extraction Engine ] ◀── [ email.message_from_bytes(RFC822) ]
├── 12-Digit Bank UTR / RRN: `\b[0-9]{12}\b`
├── Exact Credited Amount: `(?:INR|Rs\.?|₹)\s*([0-9]+(?:\.[0-9]{2})?)`
├── Bank / App Origin: HDFC, ICICI, SBI, Axis, PhonePe, Paytm, NPCI
└── Timestamp: Message RFC 2822 Date header converted to UTC epoch
                                                           │
                                                           ▼
[ Deduplication & Audit Record ] ➔ [ Dual-Corroboration Settlement Gate ]
```

---

## 3. Evidence Classification Disclosure

In accordance with Section 14 of the Master Directive:
- **Email observations are classified strictly as `SUPPORTING_EVIDENCE_ONLY` (`can_declare_settlement = false`).**
- An incoming email alert alone can never declare a transaction `FINANCIALLY_VERIFIED` without matching cryptographic device evidence (Android notification, Bank UTR, or hardware attestation).
