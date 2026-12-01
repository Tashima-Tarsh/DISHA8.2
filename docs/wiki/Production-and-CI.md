# Production and CI

DISHA8.2 is the canonical source repository. AWS production is the persistent deployment environment; isolated CI runners provide build and test validation.

```mermaid
flowchart LR
    A[Reviewed change] --> B[Required CI]
    B --> C{All checks pass?}
    C -->|No| D[Repair and retest]
    D --> B
    C -->|Yes| E[Eligible release on main]
    E --> F[Deploy tested artifacts]
    F --> G[Runtime validation]
    G --> H{Healthy?}
    H -->|Yes| I[Release record]
    H -->|No| J[Incident and rollback assessment]
```

## Release acceptance

| Gate | Evidence required |
| --- | --- |
| Source | Reviewed change and immutable revision |
| Build | Required backend, frontend and applicable integration checks |
| Deployment | Tested artifact identity and stable service rollout |
| Experience | Public route and checkout smoke tests |
| Collection | Authorized live transaction evidence, RRN, certificate and callback checks where applicable |
| Recovery | Known-good release and documented recovery procedure |

Passing CI is not proof of live collection success. Deployment health, signing readiness, observer connectivity and merchant callback acknowledgement must be assessed separately. Documentation-only changes do not request application deployment.

Private operational runbooks, access policies, resource identifiers and credentials are excluded from this public guide.
