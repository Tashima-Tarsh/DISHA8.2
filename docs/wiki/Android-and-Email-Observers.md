# Evidence observers

Agentic Pay separates payer interaction from receiving-side observations. An observation is evaluated against its source, authorization and transaction context.

| Source | Role | Boundary |
| --- | --- | --- |
| Checkout/browser | Collection activation and supporting interaction signals | Cannot establish receiving-side credit |
| Email observer | Authorized credit notification ingestion | Validate origin, account, amount, reference and timing before matching |
| Android receiver | Enrolled device observations and health | Device notification alone does not establish settlement |
| Cloud Android candidate | Receiver integration design | Runtime availability requires independent verification |

```mermaid
flowchart LR
    B[Browser signal] --> D[Collection context]
    E[Authorized email] --> V[Ingestion validation]
    A[Enrolled Android] --> O[Observer integration]
    V --> D
    O --> R[Evidence assessment]
    D --> R
    R --> S[Recorded outcome]
```

The email-backed DAACE path is implemented in the Agentic backend. Android enrollment, connectivity and observation delivery must be verified independently of APK compilation. The diagram is a logical view, not a claim that all observer channels currently certify DAACE collections.

Never publish mailbox contents, receiving account details, device credentials or customer payment records. See [Agentic Pay and DAACE](Agentic-Pay.md).
