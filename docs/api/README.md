# DISHA 8.2 Merchant API

Collect through UPI. Keep control of your money.

DISHA 8.2 (Agentic Pay) enables merchants to collect UPI payments directly
from their own applications without surrendering custody of funds. The
merchant API provides programmatic access to receiving account management,
email-based payment observation, checkout creation, and transaction
verification.

## Product Overview

DISHA is built around the principle that a business should not have to
surrender custody of its money to get a useful checkout and transaction
record. The customer pays through UPI, the receiving bank account receives
the money, and DISHA manages the collection, evidence, and merchant-facing
outcome.

**Zero Toll** is our software licensing philosophy — not a promise that
third-party payment charges never apply.

## API Base URL

| Environment | Base URL |
|-------------|----------|
| Production | `https://api.disha8-2.thenitishkr.in` |

All merchant API endpoints are prefixed with `/api`.

## Supported Environments

- **Production** — `api.disha8-2.thenitishkr.in` (TLS 1.2/1.3, AWS ALB)
- No separate Dev, UAT, or staging endpoints are exposed externally.

## Authentication Architecture

DISHA 8.2 uses a two-layer authentication model:

1. **Merchant onboarding** — Merchants self-onboard via Clerk OAuth and
   receive a DISHA API key (`dm_live_...`). The API key is returned once
   and must be stored server-side by the merchant.

2. **API authentication** — All merchant API requests include the API key
   as a Bearer token: `Authorization: Bearer dm_live_<key>`.

3. **Clerk session** — Clerk JWTs are used for the initial signup and
   callback flow. Clerk login is distinct from mailbox consent.

4. **Device credentials** — Android observer devices use separate
   pairing-code-based credentials for device-to-server communication.

## API Version

The current API version is implicit in the base URL path (`/api`). There
is no versioned path segment (e.g., `/v1/`). Breaking changes are
communicated through the merchant portal and API documentation updates.

## Supported Capabilities

| Capability | Endpoints |
|------------|-----------|
| Merchant onboarding | `POST /api/merchant/signup`, `POST /api/merchant/clerk-callback`, `GET /api/merchant/profile` |
| Receiving account management | `POST /api/accounts`, `GET /api/accounts`, `PUT /api/upi-accounts/{id}/email` |
| Email authorization | `POST /api/upi-accounts/{id}/email/google`, `GET /api/merchant/email-observer/google/callback`, `POST /api/upi-accounts/{id}/email/check`, `DELETE /api/upi-accounts/{id}/email` |
| Observer readiness | `GET /api/checkout/{order_id}/email-observation` |
| Checkout creation | `POST /api/orders` |
| Order status | `GET /api/orders`, `GET /api/checkout/{order_id}`, `GET /api/checkout/order/{order_id}` |
| Checkout verification | `POST /api/checkout/{order_id}/verify` |
| DAACE collection engine | `POST /api/daace/collection`, `GET /api/daace/{id}`, `POST /api/daace/{id}/signal`, `POST /api/daace/{id}/observe`, `POST /api/daace/{id}/close`, `GET /api/daace/capacity/{id}` |
| Callbacks | `GET /api/callback/health` |

## Documentation

| Document | Description |
|----------|-------------|
| [AUTHENTICATION.md](AUTHENTICATION.md) | API credential issuance, headers, scopes, rotation |
| [MERCHANT-ONBOARDING.md](MERCHANT-ONBOARDING.md) | Complete integration journey |
| [API-REFERENCE.md](API-REFERENCE.md) | Endpoint-by-endpoint reference |
| [EMAIL-AUTHORIZATION.md](EMAIL-AUTHORIZATION.md) | Gmail/Outlook consent flow |
| [CHECKOUT-INTEGRATION.md](CHECKOUT-INTEGRATION.md) | Checkout creation and amounts |
| [CALLBACK-INTEGRATION.md](CALLBACK-INTEGRATION.md) | Order lifecycle and callbacks |
| [ERROR-CATALOG.md](ERROR-CATALOG.md) | Error codes and resolutions |
| [PRODUCTION-CERTIFICATION.md](PRODUCTION-CERTIFICATION.md) | Test results and certification |
