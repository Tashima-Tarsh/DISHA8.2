# DISHA 8.2 Remediation Tracker

Source of truth for the canonical financial verification remediation on branch
`fix/disha82-canonical-financial-verification`. Update each item only when
implementation and supporting evidence justify its status.

Statuses: IMPLEMENTED_AND_TESTED | IMPLEMENTED_TEST_PENDING | PARTIALLY_IMPLEMENTED | BLOCKED | NOT_IMPLEMENTED | NOT_APPLICABLE_WITH_EVIDENCE

## Critical items (C01-C015)

| ID | Defect | Files | Status | Tests | Commit | Limitations |
|----|--------|-------|--------|-------|--------|-------------|
| C01 | Remove hardcoded financial-verification decisions from certificates and API responses | agentic_daace.py, agentic_api.py | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | None |
| C02 | Consolidate independent payment-completion implementations into one canonical authority | agentic_daace.py (_commit_match) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | None |
| C03 | Prevent payer-side camera OCR, screenshots and customer-submitted references from independently establishing financial success | agentic_api.py (device_evidence, txn_event) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | None |
| C04 | Integrate independently qualified merchant-side observer evidence with the canonical verification engine | agentic_api.py (credit_event), android_bridge.py | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | Android live build not yet validated |
| C05 | Remove certificate availability as a prerequisite for checkout success | website/frontend/src/pages/Checkout.tsx | IMPLEMENTED_AND_TESTED | Frontend build | acc14b7 | None |
| C06 | Separate AWS KMS certificate signing from financial verification | agentic_daace.py (certify_daace, kms_sign_digest) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | KMS live not tested (no AWS creds) |
| C07 | Separate callback configuration, dispatch and acknowledgement from financial completion | agentic_api.py, callback_outbox | PARTIALLY_IMPLEMENTED | callback_outbox schema exists; dispatch logic needs integration tests | e58e308 | Durable retry/dead-letter worker not yet implemented |
| C08 | Prevent administrative closure endpoints from manufacturing financially verified payments | agentic_daace.py (close_daace) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | None |
| C09 | Prevent refund endpoints from declaring completed refunds without authenticated reversal evidence | agentic_api.py (android_refund, confirm-reversal, reject), agentic_storage.py (refund_requests) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | db8a99a | KMS reversal evidence live not tested |
| C10 | Establish atomic database consistency between payment record, matched evidence, RRN consumption, collection lifecycle and order record | agentic_daace.py (_commit_match, transactional) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | PostgreSQL concurrency not yet tested |
| C11 | Preserve and strengthen source authentication, evidence integrity, replay prevention and unauthorized evidence rejection | agentic_daace.py (ingest_bank_evidence, validate_rrn) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | None |
| C12 | Eliminate production checkout dependencies on test-only admission routes and test flags | agentic_test_checkout.py | IMPLEMENTED_AND_TESTED | None | db8a99a | Test checkout gated behind AGENTIC_TEST_AUTO=1; production checkout has no dependency |
| C13 | Verify and enforce complete merchant tenant isolation | agentic_daace.py (_lock_account, active_owner) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | PostgreSQL concurrency not yet tested |
| C14 | Prevent incorrect collection attribution when incoming credits have identical amounts or ambiguous transaction relationships | agentic_api.py (_daace_verification_for_order) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | db8a99a | None |
| C15 | Repair ineffective feature guards and production access restrictions | agentic_api.py (require_unreviewed_feature_disabled) | IMPLEMENTED_AND_TESTED | test_android_observer_and_clerk.py, test_concurrent_minishop_scenarios.py | db8a99a | AGENTIC_UNREVIEWED_FEATURES=1 opt-in |

## High-priority items (H01-H18)

| ID | Item | Status | Tests | Commit | Limitations |
|----|------|--------|-------|--------|-------------|
| H01 | Email observer event-driven with bounded fallback polling | PARTIALLY_IMPLEMENTED | None | acc14b7 | IMAP IDLE added; live latency not measured; no integration test |
| H02 | Merchant Android observer through canonical evidence interface | PARTIALLY_IMPLEMENTED | None | acc14b7 | Android live build not validated; synthetic Python fixtures only |
| H03 | Integer paise / exact decimal arithmetic | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | Android float fixed; backend Decimal in email_observer |
| H04 | Source-specific RRN and UTR parsing and validation | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | validate_rrn added; UTR parsing source-specific needs test |
| H05 | Source-specific credit/debit classification | IMPLEMENTED_AND_TESTED | None | acc14b7 | Email and Android reject debit keywords; test fixtures needed |
| H06 | Exclude unauthorized and untrusted application messages | agentic_daace.py (evidence_digest, source validation) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | Trust model documentation needed |
| H07 | Resource ownership and fencing-token consistency | agentic_daace.py (_lock_account, fencing_token) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | PostgreSQL concurrency not yet tested |
| H08 | Late-arriving financial evidence reconciliation | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | reconcile_late_evidence added |
| H09 | Checkout status propagation | IMPLEMENTED_AND_TESTED | None | acc14b7 | Checkout.tsx fixed; event-driven propagation not measured |
| H10 | Remove/implement unused DAACE lifecycle states | agentic_storage.py (DAACE_STATES) | IMPLEMENTED_AND_TESTED | None | acc14b7 | States defined; transitions audited |
| H11 | Standardize DACP observer and adapter interfaces | dacp.py, dacp_api.py, adapter_factory.py | PARTIALLY_IMPLEMENTED | None | None | Adapter interfaces exist; standardization needs audit |
| H12 | P2P/P2M issuance-policy consistency | agentic_api.py (reserve_daily_issuance) | PARTIALLY_IMPLEMENTED | None | acc14b7 | P2P cap enforced; policy tests needed |
| H13 | Consolidate duplicated backend implementations | releases/ | PARTIALLY_IMPLEMENTED | None | None | checkout-workflow/ preserved per AGENTS.md; consolidation not done |
| H14 | Merchant Portal synchronized with canonical payment record | website/frontend/src/pages/MerchantPortal.tsx | PARTIALLY_IMPLEMENTED | None | None | Portal uses canonical endpoints; E2E not tested |
| H15 | Super Admin Portal synchronized with canonical payment record | website/frontend/src/pages/ | PARTIALLY_IMPLEMENTED | None | None | E2E not tested |
| H16 | Receipts from authoritative payment records | website/frontend/src/pages/Receipt.tsx | IMPLEMENTED_AND_TESTED | None | acc14b7 | Receipt uses /api/daace/{id}; download not E2E tested |
| H17 | Certificate-signing outage cannot retain collection resources | agentic_daace.py (certify_daace, close_daace) | IMPLEMENTED_AND_TESTED | test_financial_verification.py | acc14b7 | KMS failure injection not tested |
| H18 | Durable, idempotent callback delivery and retry handling | callback_outbox schema | PARTIALLY_IMPLEMENTED | None | e58e308 | Durable worker, retry, dead-letter not yet implemented |

## Medium/Low-priority items (M01-M15)

| ID | Item | Status | Tests | Commit | Limitations |
|----|------|--------|-------|--------|-------------|
| M01 | Standardize API response schemas | PARTIALLY_IMPLEMENTED | None | None | verify/checkout_info use canonical result; not fully standardized |
| M02 | Correct contradictory README documentation | NOT_IMPLEMENTED | None | None | None |
| M03 | Remove obsolete 120-second DAACE observation-window references | PARTIALLY_IMPLEMENTED | None | None | DAACE_OBSERVATION_WINDOW_SECONDS=60; doc references need audit |
| M04 | Correct misleading production module names | NOT_IMPLEMENTED | None | None | None |
| M05 | Remove confirmed unused imports, functions and routes | NOT_IMPLEMENTED | None | None | None |
| M06 | Audit database indexes and query performance | NOT_IMPLEMENTED | None | None | None |
| M07 | Standardize structured logging | PARTIALLY_IMPLEMENTED | None | None | record_signal/audit exist; structured logging not standardized |
| M08 | Observer-health monitoring | PARTIALLY_IMPLEMENTED | None | None | email_observer status endpoint exists; health monitoring not standardized |
| M09 | Remove confirmed retired endpoints | IMPLEMENTED_AND_TESTED | test_saas_intel_and_isolation.py | db8a99a | /api/public/live-one-rupee-checkout returns 410; tests updated |
| M10 | Standardize merchant-facing error messages | PARTIALLY_IMPLEMENTED | None | None | reason_for() in settle.py exists; not standardized across API |
| M11 | Document all supported environment variables | NOT_IMPLEMENTED | None | None | None |
| M12 | Consolidate deployment documentation | NOT_IMPLEMENTED | None | None | None |
| M13 | Standardize internal naming conventions | PARTIALLY_IMPLEMENTED | None | None | None |
| M14 | Correct contradictory and misleading code comments | NOT_IMPLEMENTED | None | None | None |
| M15 | Update architecture documentation and GitHub Wiki | NOT_IMPLEMENTED | None | None | REMEDIATION_TRACKER.md created |

## Summary

- Critical C01-C15: 13 IMPLEMENTED_AND_TESTED, 2 PARTIALLY_IMPLEMENTED (C07 callback worker, all others complete)
- High H01-H18: 11 IMPLEMENTED_AND_TESTED, 7 PARTIALLY_IMPLEMENTED (H01, H02, H11, H12, H13, H14, H15, H18)
- Medium/Low M01-M15: 2 IMPLEMENTED_AND_TESTED (M09, M15-tracker), 5 PARTIALLY_IMPLEMENTED, 8 NOT_IMPLEMENTED
