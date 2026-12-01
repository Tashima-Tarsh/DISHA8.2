# Agentic Pay and DAACE

DAACE (DISHA Adaptive Agent Collection Engine) is the transaction-scoped collection component of Agentic Pay. It coordinates receiving-account ownership, observation, matching, certification and closure.

## Collection lifecycle

```mermaid
stateDiagram-v2
    [*] --> RESERVED
    RESERVED --> COPIED: Checkout activation
    COPIED --> OBSERVING: Start observation
    OBSERVING --> CREDIT_MATCHED: Eligible evidence
    CREDIT_MATCHED --> CERTIFIED: Managed signature
    CERTIFIED --> CLOSED: Finalize collection
    RESERVED --> TIMEOUT: Reservation expires
    COPIED --> TIMEOUT: Window expires
    OBSERVING --> TIMEOUT: Window expires
    CLOSED --> [*]
    TIMEOUT --> [*]
```

This diagram shows the principal path rather than every internal transition. Resource release is a separate decision from terminal closure.

## Evidence policy

| Control | Purpose |
| --- | --- |
| Account and amount | Bind credit to the designated collection |
| Timing | Require eligible credit within the observation window |
| RRN | Require a usable, previously unconsumed reference |
| Ownership | Prevent overlapping collection ownership from creating duplicate attribution |
| Provenance | Preserve evidence origin and digest; authenticate at ingestion |

Browser interaction is a collection signal, not receiving-side credit proof. Email and enrolled Android channels have distinct validation requirements. The current DAACE matching path uses deterministic checks rather than an AI confidence score.

## Certification and merchant notifications

After matching, managed asymmetric signing produces a certificate over the canonical evidence payload. The certificate represents DISHA's evidence assertion; the current implementation does not mark it as independently financially verified.

Merchant notification uses a persisted event and stable idempotency key where configured. Merchant systems should deduplicate retries and distinguish delivery acknowledgement from collection status. Destination configuration and authentication material are intentionally omitted from public documentation.

See [Payment journey](Payment-Journey.md) and [Observers](Android-and-Email-Observers.md).
