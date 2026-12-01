<div align="center">

# DISHA 8.2
### Agentic Pay · ZERO TOLL

**Your business. Your money. Your direction.**

A non-custodial UPI collection and payment evidence platform by DishaNitish Technologies Pvt Ltd.

[Official website](https://disha8-2.thenitishkr.in/) · [Merchant workspace](https://merchant.disha8-2.thenitishkr.in/) · [Documentation](docs/wiki/Home.md)

</div>

## Built for businesses that want control over payments

DISHA brings payment collection, transaction evidence, receipts and merchant operations into a single product. Customers pay through their existing UPI applications; funds move directly through the banking network to the designated receiving account. DISHA coordinates the collection experience without taking custody of the money.

Zero Toll is our commercial philosophy: software licensing rather than a DISHA-imposed percentage charge on each transfer. Applicable third-party charges and licensing terms are separate.

## How the product works

```mermaid
flowchart TD
    M[Merchant creates collection] --> C[Customer checkout]
    C --> Q[UPI QR and payment instructions]
    Q --> U[Customer UPI application]
    subgraph Funds["External payment network"]
        U --> B[UPI and banking rails]
        B --> R[Receiving bank account]
    end
    C --> D[DAACE collection session]
    R -. Authorized credit notification .-> E[Evidence observer]
    E --> D
    D --> V{Evidence assessment}
    V -->|Match and signature| S[Collection certificate]
    V -->|Missing or conflicting evidence| X[Unconfirmed outcome]
    S --> O[Receipt and merchant notification]
    X --> O
    classDef core fill:#0f766e,color:#fff,stroke:#115e59
    class D,V core
```

DAACE (DISHA Adaptive Agent Collection Engine) manages a transaction-scoped collection lifecycle. The current checkout release introduces a 60-second observation window, QR-based collection and a downloadable PDF receipt. A matched receiving-side observation can support a signed collection certificate; the signature attests to DISHA's evidence record, not independent bank settlement.

## Product capabilities

| Experience | Purpose |
| --- | --- |
| Customer checkout | UPI QR, payment instructions, countdown and transaction status |
| DAACE collection | Transaction identity, receiving-account reservation, evidence matching and lifecycle closure |
| Evidence observers | Authorized email observations; enrolled Android receiver integration and payer-side supporting signals |
| Receipts | Transaction reference, RRN when available, certificate reference and signature status |
| Merchant workspace | Collection management, receiving accounts and reconciliation |
| Administration | Operational oversight, merchant and observer management |
| Merchant integration | Authenticated event notification with duplicate-delivery protection |

## Architecture at a glance

```mermaid
flowchart TB
    subgraph Experience["Product experience"]
        W[React website and checkout]
        M[Merchant and administration workspaces]
    end
    W --> A[Agentic Pay API]
    M --> A
    subgraph Collection["Collection and evidence services"]
        A --> D[DAACE]
        E[Authorized email observer] --> D
        N[Android observer integration] --> A
        D --> K[Certificate signing]
        D --> P[(Transaction and evidence records)]
        A --> P
        A --> F[Workflow and callback delivery]
    end
    K --> P
    P --> A
    F --> I[Merchant systems]
    classDef core fill:#0f766e,color:#fff,stroke:#115e59
    class A,D core
```

The production release architecture uses AWS, React, FastAPI and PostgreSQL, with n8n supporting the separate workflow integration. The diagrams describe logical responsibilities, not a live inventory or a guarantee that every optional integration is enabled.

## Documentation

| Guide | What you will find |
| --- | --- |
| [Platform architecture](docs/wiki/Platform-Architecture.md) | System boundaries, components and deployment model |
| [Payment journey](docs/wiki/Payment-Journey.md) | Customer-to-merchant sequence and exception paths |
| [Agentic Pay and DAACE](docs/wiki/Agentic-Pay.md) | Collection lifecycle, evidence and certification |
| [Observers](docs/wiki/Android-and-Email-Observers.md) | Evidence sources and their limitations |
| [Security and privacy](docs/wiki/Security-and-Privacy.md) | Public security principles |
| [Production and CI](docs/wiki/Production-and-CI.md) | Release quality gates |
| [Knowledge center](docs/wiki/Home.md) | Full product documentation |

## Trust and operational discipline

Payment initiation, evidence matching, certificate signing and callback delivery are distinct outcomes. Missing evidence is not treated as payment confirmation. Production readiness is assessed against actual deployment and live transaction results, not source code or a successful build alone.

This repository contains proprietary commercial software. All rights reserved. Public documentation intentionally excludes credentials, customer records and private deployment configuration.

**DISHA 8.2 — DishaNitish Technologies Pvt Ltd.**
