# Platform architecture

DISHA separates the movement of money from the collection of evidence about that movement. The system is non-custodial: UPI applications and banks execute transfers; Agentic Pay manages collection sessions, observations and merchant records.

## System context

```mermaid
flowchart LR
    C[Customer] --> D[DISHA checkout]
    M[Merchant] --> D
    D --> U[UPI application]
    U --> B[Banking network]
    B --> R[Receiving account]
    R -. Credit alert .-> E[Authorized observer]
    E --> A[Agentic Pay]
    D --> A
    A --> M
    A --> I[Merchant integration]
```

## Logical containers

```mermaid
flowchart TB
    subgraph Client["Experience"]
        R[React website, checkout and portals]
    end
    subgraph Service["Application services"]
        A[FastAPI Agentic Pay]
        D[DAACE lifecycle and matching]
        E[Email observation]
        O[Android observation integration]
        C[Callback and workflow services]
        S[Certificate signing]
    end
    subgraph Records["Persistent records"]
        P[(PostgreSQL)]
    end
    R --> A
    A --> D
    E --> D
    O --> A
    D --> S
    D --> P
    S --> P
    A --> P
    A --> C
    C --> P
    C --> M[Merchant endpoint]
    classDef core fill:#0f766e,color:#fff,stroke:#115e59
    class A,D core
```

| Component | Responsibility |
| --- | --- |
| React | Customer and operator experiences; renders server-reported status |
| Agentic API | Authenticated access, order and account operations, observer integration |
| DAACE | Collection identity, resource ownership, deterministic matching, timeout and closure |
| Email observer | Authorized credit notification ingestion and validation |
| Android observer | Enrolled receiver observations and device health; runtime availability is separately validated |
| Signing service | Signs the canonical evidence certificate using managed asymmetric signing |
| PostgreSQL | Durable collection, evidence, certificate, callback and audit records |
| Workflow compatibility | Separate checkout and n8n integration; not the primary DAACE matching engine |

## Production deployment model

```mermaid
flowchart TD
    U[Public clients] --> E[Cloud delivery and HTTPS ingress]
    E --> W[React assets]
    E --> A[Containerized application services]
    A --> P[(Persistent relational data)]
    A --> K[Managed signing]
    A --> O[Authorized observer integrations]
    A --> M[Merchant callback destinations]
```

AWS is the canonical production platform. This is a logical deployment view; it omits resource identifiers, network topology, credentials and runtime configuration. The repository uses separate build contexts for the website, Agentic backend and checkout/workflow compatibility.

## Trust boundaries and failure handling

The customer browser is not an authority for receiving-side credit. Observer ingestion must be authenticated and tied to the correct collection. Matching is distinct from certification; certification is distinct from merchant acknowledgement. A timeout, missing evidence or signing failure must not be represented as successful certification. Runtime configuration and live evidence tests are required to verify actual availability.

See [Payment journey](Payment-Journey.md), [DAACE](Agentic-Pay.md) and [Production and CI](Production-and-CI.md).
