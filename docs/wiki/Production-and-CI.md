# Production and CI

One permanent source repository: DISHA8.2. One persistent deployment environment: AWS production (Sydney).

```mermaid
flowchart LR
    A["Main branch"] --> B["Required CI"]
    B --> C["Tested images and website build"]
    C --> D["Controlled AWS release"]
    D --> E["Runtime and health verification"]
    E --> F["Release record"]
    classDef green fill:#ccfbf1,stroke:#0d9488,color:#134e4a
    class A,B,C,D,E,F green
```

Preserve known-good release identities and backups. Required checks must pass before publishing. Runtime and website health must be verified independently; record actual results, including rollback outcomes when needed. Build validation and cloud-runtime validation are separate activities. Operational details belong in the canonical repository runbook.
