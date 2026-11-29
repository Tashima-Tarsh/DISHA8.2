# DISHA 8.2 — Production Security Review & Threat Mitigation

**Document:** `docs/SECURITY_REVIEW.md`  
**System:** DISHA 8.2 Enterprise Payment Orchestration & Agentic Pay  
**Standard:** OWASP Top 10, Zero-Trust Architecture, Fail-Closed Verification  

---

## 1. Security Architecture & Threat Mitigations

| Threat Vector | Severity | Implemented Mitigation & Verification |
| :--- | :--- | :--- |
| **Spoofed Browser Callbacks** | Critical | **Fail-Closed Settlement Policy:** Browser redirects or client-side JavaScript callbacks are classified as untrusted indicators. A payment is never verified without independent corroboration. |
| **Fabricated Email Alerts** | High | **Supporting Evidence Classification:** Email alerts have `can_declare_settlement = false`. Must match ReDroid push notification or authentic bank UTR. |
| **Credential & Token Leakage** | Critical | **AES-256 Envelope Encryption:** Google OAuth tokens and IMAP passwords are encrypted before database persistence. Passwords are never returned in API payloads. |
| **Public ADB Exposure** | Critical | **Network Isolation:** ReDroid ADB port `5555` is bound strictly to `127.0.0.1` inside AWS. No public security group ingress rule permits external ADB access. |
| **Cross-Tenant Data Exposure** | High | **RS256 JWT Tenant Isolation:** Every request to `/merchant/*` is validated against Clerk JWKS, enforcing merchant ID foreign key constraints on all queries. |
| **Replay & Transaction Collision** | High | **HMAC-SHA256 Token Binding:** Unique transaction references (`TR_KEY`) and single-use challenge digests prevent replay or concurrent ₹1 collision. |

---

## 2. Cryptographic Controls

- **Transport:** TLS 1.3 enforced on CloudFront and AWS ALB.
- **Tokens:** Clerk RS256 asynchronous signature verification.
- **Transaction Binding:** HMAC-SHA256 digest calculated as:
  $$\text{TR} = \text{HMAC-SHA256}(K_{\text{TR}}, \text{session\_id} \parallel \text{amount} \parallel \text{vpa})[:35]$$
- **Data at Rest:** AWS RDS PostgreSQL storage encrypted with AWS KMS (`arn:aws:kms:ap-southeast-2:...`).
