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
- [Self-contained source verification](.github/workflows/recover-production.yml): validates that all three source contexts are in this repository. No clone of or access to the historical repository is required. The one-time import excluded database files, signing keys, environment files and old executable workflows.
- One deployment environment: **PROD**, AWS Sydney (ap-southeast-2). No additional persistent environments.
- [Controlled release](ops/release-production.sh): main pushes run all CI checks first; when explicitly enabled, the production job publishes the same tested Docker images to ECR, registers digest-pinned ECS revisions, verifies running image digests, publishes the tested website artifact, and attempts rollback on error. `PROD_RELEASE_ENABLED` must remain unset or false until cutover prerequisites are satisfied. No AWS deployment credentials were used in recovery or CI; no production data migration or IAM cutover has occurred.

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

The existing AWS deployment role is scoped to the historical repository; the new repository is not yet an authorized deployment source. Keep the historical repository archived until the first approved and verified new release; its source is no longer needed by the new CI. Establish reviewed least-privilege OIDC access and protected production release controls only after CI and application validation. Locate and independently verify the actual Android host, ADB readiness, authenticated streaming and observer health; APK/contract tests are not runtime verification.

The repository is currently public. License notices are not access controls; private visibility is recommended for proprietary production source. Confirm corporate rights and license terms with legal counsel before commercial licensing.

### Production release configuration

Configure a single protected GitHub environment named `production`, restricted to main, and repository-level Actions variables for the release switch and the following target identifiers. Do not put credentials in variables or source. Resolve the exact values from the existing AWS resources, not by provisioning replacements.

| Variable | Purpose |
| --- | --- |
| PROD_RELEASE_ENABLED | Remain false/unset until all cutover checks pass |
| PROD_ROLE_ARN | Reviewed repository-specific GitHub OIDC deployment role |
| PROD_AWS_ACCOUNT | Expected AWS account ID |
| PROD_ECS_CLUSTER | Existing production ECS cluster |
| PROD_CHECKOUT_SERVICE / PROD_AGENTIC_SERVICE / PROD_WORKFLOW_SERVICE | Existing ECS services |
| PROD_CHECKOUT_ECR / PROD_AGENTIC_ECR / PROD_WORKFLOW_ECR | Existing immutable ECR repositories |
| PROD_WEBSITE_BUCKET / PROD_WEBSITE_DISTRIBUTION | Existing website S3 bucket and CloudFront distribution |
| PROD_CHECKOUT_HEALTH_URL / PROD_AGENTIC_HEALTH_URL | Verified HTTPS health endpoints |

The existing role does not have all read permissions required for the release script. The reviewed new role needs scoped ECR publishing and manifest reads, ECS service and task description/listing, task-definition registration and update, restricted iam:PassRole for the existing runtime roles, task tagging if needed, S3 reads/writes for the website objects (delete only where rollback requires it), and the existing CloudFront invalidation operations. Never grant broad administrative access to GitHub Actions. Configure exact OIDC repository identity and production environment trust; verify the real subject and protect main. Do not remove historical trust until successful cutover.

The first release needs a verified database backup and migration compatibility review, real Android host and observer verification, and removal of synthetic financial-verification paths in all affected contexts. The release script's rollback restores task-definition and website object versions on ordinary failures, not database migrations, forced runner termination or independent external deployments. Keep an operator rollback runbook and retain old digests. Passing isolated CI does not by itself prove production payment correctness or Android runtime availability.

After configuration and review, enable the release switch and push a reviewed main commit. Confirm that the three running task image digests and website release metadata match the tested commit, check every portal, and only then retire historical deployment trust.
