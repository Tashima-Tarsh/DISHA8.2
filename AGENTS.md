# DISHA 8.2 engineering instructions

Powered by DishaNitish Technologies Pvt Ltd.

This repository is the canonical source for future DISHA 8.2 work. Do not fetch or depend on the historical checkout repository for builds, tests or releases.

## Component ownership

- releases/checkout-workflow/: checkout backend, its bundled frontend, database migrations, n8n workflow and container builds.
- releases/agentic/: Agentic Pay backend and its runtime tests.
- releases/website/checkout/frontend/: official website and portal frontend.
- releases/website/recovery-agent/: candidate Android observer, APK and cloud-agent source.
- ops/release-production.sh: controlled AWS deployment.
- .github/workflows/production-ci.yml: canonical CI and gated main release.

The directories are separate production build contexts recovered from different deployed source revisions. SOURCE_REVISION is provenance, not an instruction to fetch old code. Shared code changes must be explicitly reviewed across affected build contexts; do not assume changing a website component updates a separately built backend frontend.

## Release rules

One persistent environment: AWS PROD in ap-southeast-2. No Dev, UAT, staging or Railway deployment. No mandatory Windows host. Test changes in isolated CI runners. Keep main releasable. All required CI jobs must pass before publishing. Release must use tested images and immutable digests, preserve runtime configuration, and verify ECS task stability and website contents.

Never commit production credentials, payment or mailbox contents, private signing keys or database dumps. Do not replace real device status with synthetic telemetry. Never convert simulated or payer-asserted payment evidence into a financially verified payment. Do not bypass security or application integrity checks.

AWS deployment authority belongs only to DISHA8.2 main. Eligible deployed-source changes on main request a release after all CI jobs pass. Set the repository variable PROD_RELEASE_ENABLED=false to pause releases. Review production readiness before pushing changes; keep financial verification fail-closed and preserve rollback capability. Never claim full synchronization or Android runtime availability based only on source import, OIDC access or passing tests.
