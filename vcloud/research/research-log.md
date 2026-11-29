DISHA vCloud Mobile OS — Research Log
======================================

Format: YYYY-MM-DD | Entry type | Summary | Status | External dependency

[2026-11-29] | INIT | Project initialized. vcloud/ directory structure created per directive #17. GrapheneOS Android 17 build requirements researched. | PLANNING | None

[2026-11-29] | BUILD_ENV | GrapheneOS build requirements documented:
  - Host OS: x86_64 Linux (Ubuntu 24.04 / Debian 12 / Arch)
  - Tools: repo, python3, git, gnupg, node.js 24 LTS
  - RAM: 32 GiB minimum
  - Disk: 136 GiB+ sync, 100 GiB+ build
  - Kernel: 6.18
  - Targets: ARM64 Pixel devices; x86_64 cuttlefish emulator only | RESEARCH | None

[2026-11-29] | EUICC | eUICC/LPA interface design documented:
  - OpenEUICC reference implementation under evaluation
  - AWS Nitro Enclaves for secure key storage
  - GSMA RSP.2/RSP.3 specifications for interface contract
  - Carrier approval dependency flagged as external approval required | RESEARCH | Carrier approval required

[2026-11-29] | OBSERVER | Five-channel payment observer architecture documented:
  - Google Pay, PhonePe, Gmail, SMS, bank API
  - Common evidence structure with SHA-256 digest
  - Security constraints: no OTP/PIN collection, no unrelated email access | PLANNING | None

[2026-11-29] | MATCHING | Transaction matching engine architecture documented:
  - 7-step matching algorithm (amount, account, status, time window)
  - Ambiguity handling (no FIFO/arbitrary selection)
  - Single callback rule
  - Database constraints (UNIQUE on transaction_reference)
  - 120-second callback SLA | PLANNING | None

[2026-11-29] | CI_STATUS | DISHA 8.2 checkout CI failing on production release branch:
  - 4 root causes identified and fixed across 3 build contexts
  - CI re-run in progress after commit 7b10714
  - All three contexts: checkout-workflow, website, agentic | IN_PROGRESS | None

Security Review Items
---------------------
- SELinux enforcement preserved (not modified)
- Verified boot / AVB integration required
- Hardware attestation chain to verified boot key
- No firmware/OS modifications without release-key signing
- Bootloader locking enables full verified boot

Research Dependencies (External Approval Required)
--------------------------------------------------
- Carrier eSIM provisioning agreements (Airtel, Jio, Vi)
- TRAI / DoT regulatory approval for eSIM-based mobile connectivity
- Indian RBI / NPCI compliance for UPI device binding
- GSMA RSP compliance certification
- Bank API consent and OAuth 2.0 integration

Testing Requirements
--------------------
- Android system boot test
- Kernel compatibility test
- Persistent storage encryption test
- Network recovery test
- Play Store installation test
- Google account authentication test
- Gmail notification delivery test
- eSIM management availability test
- Authorized carrier profile provisioning test
- Real SMS reception test
- GPay/PhonePe/banking app compatibility test
- Agent isolation test
- UTR matching test
- Duplicate evidence test
- Conflicting evidence test
- Forged evidence rejection test
- Duplicate callback prevention test
- Callback retry test
- Service restart test
- Concurrent payment processing test
- Audit logging test
- Security policy enforcement test

Financial Validation (External Approval Required)
-------------------------------------------------
- User-authorized ₹1 payment for initial financial validation
- Laboratory simulations may be used for development but never as production evidence
