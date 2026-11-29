# DISHA 8.2 — Agentic Pay

**Powered by DishaNitish Technologies Pvt Ltd.**

Proprietary commercial software. All rights reserved. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Existing rights and original snapshot licenses are preserved in each snapshot and [licenses/PCL-1.0-original.txt](licenses/PCL-1.0-original.txt).

## Production-aligned recovery

Source repository: [Tashima-Tarsh/checkout](https://github.com/Tashima-Tarsh/checkout). Recovery uses source identities resolved from the running AWS ECS image digests and the website S3 release metadata on 2026-11-29, not a blind copy of old main.

| Runtime component | Recovered source | Original revision |
| --- | --- | --- |
| Checkout and n8n workflow | [releases/checkout-workflow](releases/checkout-workflow/) | `25653c69cb40b82300453b2e19c98fe552d374c0` |
| Agentic Pay | [releases/agentic](releases/agentic/) | `cfce96ddf038ddf1ee0b24b931e7d6b3620349db` |
| Official website | [releases/website](releases/website/) | `2f61703ddbbc39e20b706c790f298cd877c745f4` |

The website snapshot also contains Android/ReDroid candidate source. Its presence in Git does not establish that a cloud Android runtime is deployed. The corporate footer update is a separate source change after the recovery commit.

## CI and deployment

- [Production-source CI](.github/workflows/production-ci.yml): validates each component in its own source context, with isolated test databases, Docker builds, n8n tests, website build, Android APK build and mocked cloud agent contract tests.
- [Recovery workflow](.github/workflows/recover-production.yml): imports original public source at pinned revisions, excludes database files, signing keys, environment files and old executable CI workflows; runs validation against the imported commit.
- One deployment environment: **PROD**, AWS Sydney (ap-southeast-2). No additional persistent environments.
- No AWS deployment credentials are used by these workflows. No automatic release, production data migration or IAM cutover has occurred.

## Public endpoints

- Official website: https://disha8-2.thenitishkr.in/
- Super Admin: https://superadmin.disha8-2.thenitishkr.in/
- Merchant Portal: https://merchant.disha8-2.thenitishkr.in/
- Agentic Pay: https://agenticpay.disha8-2.thenitishkr.in/
- Support: https://support.disha8-2.thenitishkr.in/
- Checkout: https://checkout.disha8-2.thenitishkr.in/
- Receipt: https://receipt.disha8-2.thenitishkr.in/
- API: https://api.disha8-2.thenitishkr.in/
- Status: https://status.disha8-2.thenitishkr.in/

Endpoint identities are intended routing, not a claim of successful end-to-end verification.

## Release blockers

This is source reconstruction, not a byte-for-byte ECR image or S3 artifact recovery. No production database, mailbox, live configuration or secrets were exported. Source snapshots may contain historical defects, including simulated payment or Android data; do not deploy before independent security and functional review. Keep financial verification disabled where trustworthy evidence has not been demonstrated.

The existing AWS deployment role is scoped to the old repository; the new repository is not yet an authorized deployment source. Establish reviewed least-privilege OIDC access and protected production release controls only after CI and application validation. Locate and independently verify the actual Android host, ADB readiness, authenticated streaming and observer health; APK/contract tests are not runtime verification.

The repository is currently public. License notices are not access controls; private visibility is recommended for proprietary production source. Confirm corporate rights and license terms with legal counsel before commercial licensing.
