# DISHA 8.2 engineering instructions

Powered by DishaNitish Technologies Pvt Ltd.

This repository is the canonical source for future DISHA 8.2 work. Do not fetch or depend on the historical checkout repository for builds, tests or releases.

## Canonical components — mandatory boundaries

- **Agentic backend:** `releases/agentic/checkout/`. Start only through `checkout.production_entrypoint` → `checkout.agentic_app:app`. Build with `releases/agentic/Dockerfile.agentic` (default Dockerfile is identical).
- **Only customer-facing frontend:** `releases/website/checkout/frontend/` — existing React website, checkout, receipt and portals. Preserve Clerk authentication, React design and public URLs.
- **Android candidate:** `releases/website/recovery-agent/`. Do not alter it for web callback repairs.
- **Checkout/workflow compatibility:** `releases/checkout-workflow/` supports the existing separate checkout and n8n release contract. Never use it to implement the Agentic checkout, email observer, Super Admin or merchant portal. Its obsolete research protocol and bundled UI are removed; preserve existing compatibility API, credentials, migration history and n8n. Do not remove the active service until dependencies are migrated and tests pass.
- **Deployment:** `ops/release-production.sh` and `.github/workflows/production-ci.yml` govern canonical releases. Do not rewrite authentication or infrastructure to repair a feature.

The retired PDEP server, standalone HTML portals, PDEP demo startup, and legacy token login are not valid implementations of the Agentic React product. Do not restore them from archives, historical revisions or other release directories.

## Email checkout contract

Use the existing Agentic email observer and dedicated observation schema. Preserve cryptographic email authentication, credit-only semantics, exact decimal amount, receiving-account binding, genuine RRN and replay protection. Do not invent a replacement table or weaken authentication. Preserve existing VPA and ownership during authorized account-number correction; derive the suffix from the actual bank account number. The React checkout consumes the deployed email-observation endpoint. HTTP 200 and ECS health are not proof of successful email matching or a payment.

For a scoped repair, edit only the requested canonical components. Confirm the actual deployed source and endpoint before making changes. Never guess account IDs, tokens or credentials. Stop at a documented blocker instead of changing unrelated services. Report code changes, test results and deployment status separately.

## Release rules

One persistent environment: AWS PROD in ap-southeast-2. No Dev, UAT, staging or Railway deployment. No mandatory Windows host. Test changes in isolated CI runners. Keep main releasable. All required CI jobs must pass before publishing. Release must use tested images and immutable digests, preserve runtime configuration, and verify ECS task stability and website contents.

Never commit production credentials, payment or mailbox contents, private signing keys or database dumps. Do not replace real device status with synthetic telemetry. Never convert simulated or payer-asserted payment evidence into a financially verified payment. Do not bypass security or application integrity checks.

AWS deployment authority belongs only to DISHA8.2 main. Eligible deployed-source changes on main request a release after all CI jobs pass. Set the repository variable PROD_RELEASE_ENABLED=false to pause releases. Review production readiness before pushing changes; keep financial verification fail-closed and preserve rollback capability. Never claim full synchronization or Android runtime availability based only on source import, OIDC access or passing tests.

## Project tracking and documentation

Every substantial change must create or reference a GitHub issue in DISHA8.2 before implementation. Update the issue with actual progress, related commits, validation and outstanding limitations. Close work only after acceptance criteria and any required production verification are satisfied. Use the master Projects board when connected. Maintain product documentation in docs/wiki and publish corresponding Wiki pages when native Wiki access is available. Keep the README product-facing. Public issues must contain only sanitized information. CI failures are tracked by the dedicated main CI issue workflow; do not disable checks to close issues.

## Bounded engineering

Follow existing repository and component requirements first. Use karpathy-guidelines and disha-execution under .agents/skills for substantive changes. For simple requests answer directly. Define one observable acceptance check, bound diagnosis to three probes or two minutes, change only the responsible code, then verify. Reuse recent evidence. Parallelize independent reads only when permitted. Never discard local edits.

Use disha-implementation for edits, disha-research for scientific evidence and disha-verification for independent review when delegation is authorized. Keep credentials out of files and responses. Confirm destructive actions, IAM changes, spending and production access. Approval settings never override applicable restrictions. Use exact allowlisted checks only after reviewing the working tree and dependencies.

Keep payment verification fail-closed. Use approved nonproduction identities only for development. Never load cricket state, customer data, payment credentials or production secrets into experiments. Follow the release and component constraints in this repository. Recheck CI before any explicitly authorized release.

Targeted check from the repository root in its trusted environment: `python .agents/skills/disha-execution/check_callback.py`. Report the revision, command, result, and limitations. Keep deployment verification separate.
