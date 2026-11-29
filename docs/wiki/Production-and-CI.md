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

### Website publishing permissions

The GitHub main release role needs `s3:GetObject`, `s3:PutObject`, and
`s3:DeleteObject` on each exact index key in `ops/release-production.sh`.
Deletion is used for rollback only when the index was absent before the release.
When adding a published route, update the exact-key role policy alongside the
release change. The hashed asset prefixes retain their separate upload grant.
