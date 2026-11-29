# DISHA 8.2 — Agentic Pay

**Powered by DishaNitish Technologies Pvt Ltd.**

Proprietary commercial software. All rights reserved. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Existing rights and original snapshot licenses are preserved in each snapshot and [licenses/PCL-1.0-original.txt](licenses/PCL-1.0-original.txt).

## Production-aligned recovery

**Canonical repository: [Tashima-Tarsh/DISHA8.2](https://github.com/Tashima-Tarsh/DISHA8.2).** The historical checkout repository is not required for builds, tests or releases. Recovery uses source identities resolved from the running AWS ECS image digests and the website S3 release metadata on 2026-11-29, not a blind copy of old main.

| Runtime component | Recovered source | Original revision |
| --- | --- | --- |
| Checkout and n8n workflow | [releases/checkout-workflow](releases/checkout-workflow/) | `25653c69cb40b82300453b2e19c98fe552d374c0` |
| Agentic Pay | [releases/agentic](releases/agentic/) | `cfce96ddf038ddf1ee0b24b931e7d6b3620349db` |
| Official website | [releases/website](releases/website/) | `2f61703ddbbc39e20b706c790f298cd877c745f4` |

The website snapshot also contains Android/ReDroid candidate source. Its presence in Git does not establish that a cloud Android runtime is deployed. The corporate footer update is a separate source change after the recovery commit.

## CI and deployment

- [Production-source CI](.github/workflows/production-ci.yml): validates each component in its own source context, with isolated test databases, Docker builds, n8n tests, website build, Android APK build and mocked cloud agent contract tests.
- [Self-contained source verification](.github/workflows/recover-production.yml): validates that all three source contexts are in this repository. No clone of or access to the historical repository is required. The one-time import excluded database files, signing keys, environment files and old executable workflows.
- One deployment environment: **PROD**, AWS Sydney (ap-southeast-2). No additional persistent environments.
- [Controlled release](ops/release-production.sh): main pushes changing deployed source contexts run all CI checks first, then publish the exact tested container images, update ECS revisions pinned by digest, validate running tasks and target health, and publish and verify the website artifact. Ordinary failures attempt rollback. Documentation-only root changes do not deploy. A repository Actions variable `PROD_RELEASE_ENABLED=false` pauses deployment; otherwise eligible code pushes trigger it. An explicit workflow dispatch with deploy=true can also request a release.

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

## Release blockers and cutover

This is source reconstruction, not a byte-for-byte ECR image or S3 artifact recovery. No production database, mailbox, live configuration or secrets were exported. Source snapshots may contain historical defects, including simulated payment or Android data; do not deploy before independent security and functional review. Keep financial verification disabled where trustworthy evidence has not been demonstrated.

AWS OIDC authority has been transferred to the dedicated DISHA8.2 main release role. Actual role assumption and read access passed in GitHub Actions. IAM policy simulation with Sydney region context allowed ECR publication, ECS registration/update and website writes. The historical deployment role has an explicit deny and its original OIDC trust is disabled. No running services were changed during the IAM cutover. Locate and independently verify the actual Android host, ADB readiness, authenticated streaming and observer health; APK/contract tests are not runtime verification.

The repository is currently public. License notices are not access controls; private visibility is recommended for proprietary production source. Confirm corporate rights and license terms with legal counsel before commercial licensing.

### Production release configuration and migration record

The main workflow contains existing production resource identifiers (not AWS credentials). AWS trust is restricted to the immutable DISHA8.2 repository identity and refs/heads/main. It intentionally uses branch-bound OIDC rather than an unverified GitHub environment restriction. GitHub administrative settings for branch protection and private visibility require the repository owner.

Old main comparison: 500 of 504 original file contents are present byte-for-byte. The remaining four are a database, debug signing keystore, signing properties and an environment template rewritten for cloud use. Historical workflows are stored as non-executable text under archive/legacy-ci, and draft PR 118 is preserved as a patch for review. No CI job clones the historical repository. Candidate website-side backend and Android code are not separate production services.

Before the first actual rollout, review database backup/restoration, migration compatibility, real observer functionality and financial evidence safety. The release script's rollback attempts to restore task revisions and website objects, but not database migrations, interrupted runners or independent deployments. No new application release has been performed during the IAM transfer. A green CI or successful OIDC probe alone does not prove deployed source equivalence.
