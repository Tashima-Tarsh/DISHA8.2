DISHA vCloud Mobile OS — Security Design
========================================

Purpose
-------
Define the security architecture for DISHA vCloud Mobile OS, preserving
GrapheneOS security properties while adding DISHA-specific payment observation
capabilities.

Security Principles
-------------------
1. Payer device treated as hostile
2. No screenshot, UTR, browser resume, or synthetic local signing sets financially_verified
3. Financially verified remains 0 until server-confirmed debit match
4. SELinux enforcement preserved (never weakened)
5. Verified boot / AVB integration required
6. Hardware attestation chains to verified boot key fingerprint
7. Bootloader locking enables full verified boot
8. No firmware/OS modifications without release-key signing

Security Layers
---------------
Layer 1 — Hardware (TEE / Secure Element)
  - Verified boot public key installed in secure element
  - Rollback protection based on security patch level
  - Hardware-based attestation (Auditor app / attestation.json)
  - verifiedBootState must be "Verified" or "SelfSigned" with permitted GrapheneOS key

Layer 2 — OS (GrapheneOS)
  - SELinux in enforcing mode
  - Application sandboxing preserved
  - Cryptographic security preserved
  - Verified boot protections wherever supported

Layer 3 — Application (DISHA Observer)
  - NotificationListenerService with authorized packages only
  - AccessibilityService with explicit user consent
  - Encrypted persistent storage (file-based encryption)
  - No OTPs, PINs, UPI PINs transmitted
  - No unrelated private messages collected

Layer 4 — Network (AWS)
  - Private VPC networking
  - Encrypted EBS volumes
  - AWS KMS for key management
  - CloudWatch monitoring
  - No publicly accessible ADB
  - No local Windows host dependency

Layer 5 — Financial (Matching Engine)
  - Database constraints (UNIQUE on transaction_reference)
  - Atomic evidence consumption
  - Append-only evidence ledger
  - Workers cannot independently authorize settlement
  - 120-second callback SLA

Security Review Status
----------------------
[2026-11-29] Security architecture documented.
   - All 5 layers defined
   - Security principles align with AGENTS.md release rules
   - External approval dependencies flagged
   - Testing requirements documented
