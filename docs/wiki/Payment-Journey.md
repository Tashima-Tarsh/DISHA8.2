# End-to-end payment journey

The design separates money movement from observation and reconciliation.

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

A customer initiates payment through their existing UPI application. Agentic Pay correlates transaction-specific supporting observations with the order. Missing, conflicting or ambiguous observations remain pending or require review. A supporting evidence match is not independently verified bank settlement.
