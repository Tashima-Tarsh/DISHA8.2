# DAACE Vision diagnostics

Issue #100. Diagnostic-only change; no checkout redesign, new permissions, financial decisions, callback destinations or timeouts.

CloudWatch Agentic log: search the public DAACE reference, then the associated trace value (truncated SHA-256 of internal DAACE ID). Client events are untrusted observations, deduplicated for 120 seconds with bounded process-local memory. Server events separately identify frame receipt, OCR completion, HTTP rejection and visual verdict. Callback worker logs a delivery trace after the existing outbox transaction commits successfully, for DAACE-linked callbacks only.

No frames, OCR text, raw RRN, VPA, URLs, credentials or device fingerprints are logged. No diagnostic event certifies payment. Rejected or unsupported capture does not alter the payment journey. A missing diagnostic can also indicate a network or browser reporting failure. Historical payments cannot be reconstructed from telemetry that was not collected.

CI verifies server event allowlisting, origin validation, deduplication, no financial writes and private field omission. Live browser/device tracing remains required.

## React origin correction (issue #102)

The canonical React checkout uses the public website origin, already permitted by the CORS middleware. Production's shared login origin allowlist did not include that origin, so the Vision diagnostic and receipt handlers rejected it before processing. Both handlers now allow that exact website origin in addition to the previous origin policy. The shared login guard is unchanged. Regression tests exercise the actual deployed allowlist and reject untrusted origins; the explicit Agentic CI test command includes these tests. No browser capture capability or payment-verification behavior is changed.
