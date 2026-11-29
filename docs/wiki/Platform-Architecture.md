# Platform architecture

The product architecture combines checkout, merchant operations, evidence coordination and cloud observer integration. The following describes the intended design, not a live infrastructure inventory.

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

The canonical repository contains separate production build contexts for checkout/workflow, Agentic Pay and the website. AWS is the production foundation. Runtime verification remains separate from architecture and source documentation.
