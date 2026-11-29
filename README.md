<div align="center">

# DISHA 8.2

### Agentic Pay · ZERO TOLL

**Powered by DishaNitish Technologies Pvt Ltd.**

*Your business. Your money. Your direction.*

[**Official Website**](https://disha8-2.thenitishkr.in/) &nbsp; · &nbsp; [**Super Admin Dashboard**](https://superadmin.disha8-2.thenitishkr.in/)

</div>

---

## What is DISHA 8.2?

DISHA 8.2 is an intelligent, non-custodial UPI payment orchestration and verification platform built for businesses that want greater control over their payments, transaction records and commercial infrastructure.

Agentic Pay connects customer checkout, direct bank-to-bank UPI payments, coordinated evidence observers and merchant reconciliation in one unified experience. Customers use their existing UPI applications, while merchants manage receiving accounts, payment references, transaction status and operational visibility from a central workspace.

### The Zero Toll philosophy

Money should move from the customer to the merchant without DISHA taking custody of the funds. **Zero Toll** is our commercial design philosophy: predictable software licensing instead of a DISHA-imposed percentage toll on every money transfer. Applicable third-party charges and commercial licensing terms remain separate.

---

## End-to-end payment journey

The following diagram illustrates the intended customer, merchant and agentic verification journey, including the Android and email observer channels.

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"Arial, sans-serif","fontSize":"13px","lineColor":"#64748b","primaryTextColor":"#172033"}}}%%
flowchart TD
    subgraph EXPERIENCE["01 · Customer & merchant experience"]
        direction LR
        M["Merchant creates an order"]
        C["Customer opens checkout"]
        Q["UPI ID · QR · Payment link"]
        M --> C --> Q
    end

    subgraph MONEY["02 · Direct movement of money"]
        direction LR
        U["Customer UPI app"]
        PB["Payer bank"]
        R["UPI payment rails"]
        MB["Merchant bank account"]
        U --> PB --> R --> MB
    end

    subgraph OBSERVE["03 · Agentic evidence channels"]
        direction LR
        D["Debit observer<br/>Browser return & payer signals"]
        A["Credit observer<br/>Authorized Android / ReDroid"]
        E["Email observer<br/>Authorized payment notifications"]
        F["Order reconciliation<br/>Amount · Reference · Time"]
    end

    Q --> U
    U -. "Return to checkout" .-> D
    MB -. "Payment-related observations" .-> A
    MB -. "Payment alerts, when available" .-> E
    M --> F
    D --> O["Agentic Pay<br/>Coordinated evidence assessment"]
    A --> O
    E --> O
    F --> O
    O --> N["n8n orchestration<br/>Dispatch & pending acknowledgement"]
    N --> V{"Evidence decision"}
    V -->|"Sufficient supporting evidence"| MATCH["Evidence matched"]
    V -->|"Missing, conflicting or ambiguous"| REVIEW["Pending / Review"]
    MATCH --> L["Transaction ledger & audit"]
    REVIEW --> L
    L --> S["Customer status · Receipt"]
    L --> B["Merchant & Super Admin dashboards"]

    classDef experience fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e,stroke-width:1.5px
    classDef money fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:1.5px
    classDef observer fill:#f3e8ff,stroke:#9333ea,color:#581c87,stroke-width:1.5px
    classDef agent fill:#0f766e,stroke:#115e59,color:#ffffff,stroke-width:2px
    classDef outcome fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:1.5px
    classDef result fill:#e0e7ff,stroke:#4f46e5,color:#312e81,stroke-width:1.5px
    class M,C,Q experience
    class U,PB,R,MB money
    class D,A,E,F observer
    class O,N,V agent
    class MATCH,REVIEW outcome
    class L,S,B result
    style EXPERIENCE fill:#f0f9ff,stroke:#7dd3fc,color:#0c4a6e
    style MONEY fill:#f0fdf4,stroke:#86efac,color:#14532d
    style OBSERVE fill:#faf5ff,stroke:#d8b4fe,color:#581c87
```

**The payment and verification journeys are separate:** banks and UPI applications move the money; DISHA coordinates observations and records the evidence. An evidence match is not, by itself, proof of bank settlement.

---

## Platform architecture

A unified product architecture connects customer experiences, merchant operations, agentic intelligence and the cloud Android observer design, with AWS as the production foundation.

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"Arial, sans-serif","fontSize":"13px","lineColor":"#64748b","primaryTextColor":"#172033"}}}%%
flowchart TD
    subgraph ACCESS["Experience layer"]
        direction LR
        W["Official website"]
        C["Customer checkout"]
        M["Merchant workspace"]
        S["Super Admin dashboard"]
        G["Agent workspace"]
    end

    EDGE["Secure cloud access<br/>CloudFront · Load balancing"]
    ACCESS --> EDGE

    subgraph CORE["DISHA 8.2 · Agentic Pay"]
        direction LR
        CHECK["Checkout & order management"]
        ROUTE["UPI account management<br/>P2P / P2M · Routing"]
        AGENT["Agent intelligence<br/>Evidence coordination"]
        FLOW["n8n workflow orchestration"]
        LEDGER["Reconciliation & ledger"]
        AUTH["Access control & device enrollment"]
        CHECK --> AGENT
        ROUTE --> CHECK
        AGENT --> FLOW
        AGENT --> LEDGER
        AUTH --> AGENT
    end

    EDGE --> CHECK
    EDGE --> AUTH
    EDGE --> AGENT

    subgraph DEVICE["Observer integration design"]
        direction LR
        BR["Browser evidence"]
        RED["Cloud Android / ReDroid<br/>Authorized receiver device"]
        AO["Android observer<br/>Notifications & heartbeat"]
        MAIL["Email observer<br/>Authorized mailbox"]
        RED --> AO
    end

    C -.-> BR
    BR --> AGENT
    AO --> AGENT
    MAIL --> AGENT
    AUTH -. "Authorized enrollment" .-> RED

    subgraph DATA["AWS production foundation"]
        direction LR
        DB[("PostgreSQL<br/>Orders · Evidence · Audit")]
        CACHE[("Redis<br/>Workflow coordination")]
        ECS["Container services"]
        STORE["Website assets"]
    end

    LEDGER --> DB
    CHECK --> DB
    FLOW --> CACHE
    ECS -. "Application runtime" .-> CORE
    STORE -. "Website delivery" .-> EDGE

    subgraph INSIGHT["Business intelligence"]
        direction LR
        TX["Transaction & financial intelligence"]
        DEV["Android fleet & observer status"]
        SEC["Security · API · System audit"]
    end

    LEDGER --> TX
    AGENT --> DEV
    AUTH --> SEC
    TX --> S
    DEV --> S
    SEC --> S
    TX --> M

    classDef access fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e,stroke-width:1.5px
    classDef core fill:#ccfbf1,stroke:#0d9488,color:#134e4a,stroke-width:1.5px
    classDef intelligence fill:#0f766e,stroke:#115e59,color:#ffffff,stroke-width:2px
    classDef device fill:#f3e8ff,stroke:#9333ea,color:#581c87,stroke-width:1.5px
    classDef data fill:#ffedd5,stroke:#ea580c,color:#7c2d12,stroke-width:1.5px
    classDef insights fill:#e0e7ff,stroke:#4f46e5,color:#312e81,stroke-width:1.5px
    class W,C,M,S,G,EDGE access
    class CHECK,ROUTE,FLOW,LEDGER,AUTH core
    class AGENT intelligence
    class BR,RED,AO,MAIL device
    class DB,CACHE,ECS,STORE data
    class TX,DEV,SEC insights
    style ACCESS fill:#f0f9ff,stroke:#7dd3fc,color:#0c4a6e
    style CORE fill:#f0fdfa,stroke:#5eead4,color:#134e4a
    style DEVICE fill:#faf5ff,stroke:#d8b4fe,color:#581c87
    style DATA fill:#fff7ed,stroke:#fdba74,color:#7c2d12
    style INSIGHT fill:#eef2ff,stroke:#a5b4fc,color:#312e81
```

---

## The DISHA experience

| Capability | What it means for the business |
| :--- | :--- |
| **Intelligent checkout** | A simple UPI payment journey using payment links, QR codes and existing customer UPI apps. |
| **Agentic Pay** | Coordinated observation and evidence assessment tied to individual transactions. |
| **UPI account management** | Organize receiving accounts, P2P and P2M payment modes and account registration. |
| **Android observer** | Authorized receiver-device enrollment, heartbeats and payment-related notification observations; cloud Android is part of the integration design. |
| **Email observer** | An additional channel for authorized mailbox observations and payment references. |
| **Merchant intelligence** | Orders, receiving accounts, transaction records and reconciliation in one workspace. |
| **Super Admin intelligence** | Central visibility into merchants, agents, Android fleet, workflow orchestration, infrastructure, financial records, API activity and audit information. |
| **Transaction ledger** | Traceable evidence, references, receipts and exceptions to support reconciliation. |

---

## Benefits

| **For your business** | **For your customers** |
| :--- | :--- |
| Direct receipt of funds into the designated bank account | Familiar UPI payment experience |
| Greater control over payment operations and transaction data | No additional DISHA application required for checkout |
| Predictable commercial licensing philosophy | Clear amount and payment reference |
| Reduced dependency on manual reconciliation | Transparent payment status |
| Centralized operational and financial visibility | Direct payment to the merchant |
| Evidence-led review of uncertain or conflicting transactions | A clearer receipt and checkout journey |

<div align="center">

---

### ZERO TOLL · GREATER OWNERSHIP · INTELLIGENT PAYMENTS

**DISHA 8.2 — Powered by DishaNitish Technologies Pvt Ltd.**

Proprietary commercial software. All rights reserved.

</div>
