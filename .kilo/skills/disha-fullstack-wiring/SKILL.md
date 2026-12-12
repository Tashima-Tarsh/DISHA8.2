---
name: disha-fullstack-wiring
description: Trace DISHA 8.2 React and Agentic API integration for checkout, authenticated merchant workflows and payment evidence.
---

# disha-fullstack-wiring

Follow root AGENTS.md. This skill applies only to the canonical Agentic API and original React application.

## Scope
- Backend: releases/agentic/checkout/
- Frontend: releases/website/checkout/frontend/
- Existing Clerk and Agentic Super Admin authorization.
- Never implement the Agentic feature in checkout-workflow, copied backend modules under website, historical PDEP or standalone HTML.

## Required verification
Trace React handler → authenticated API request → registered Agentic route → authorization and tenant ownership → business logic → database transaction → response → React state. Verify method, schema, errors and audit behavior. For email checkout, prove that the authenticated polling worker records a genuine matching credit and that the observation endpoint reads the same record. Preserve exact decimal amounts, account binding, RRN uniqueness and all verification protections. Use isolated fixtures for tests; never fabricate production evidence.

## Execution rules
Use the smallest change that fixes the confirmed defect. Do not add duplicate routers, alternative login, extra database schemas or legacy fallback. Do not guess credentials or account IDs. Do not change DNS, IAM, CloudFront or unrelated services for a callback repair. Do not delete payment history or migrations. A passing build, healthy ECS task or HTTP 200 is not a functional payment test. Clearly distinguish local tests, deployed code and real payment observations. Stop and report exact blockers.

Use the root release contract; do not trigger unrelated releases. Only report completion for verified acceptance criteria.
