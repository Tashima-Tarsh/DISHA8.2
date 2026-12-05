# Authentication

DISHA 8.2 merchant API authentication uses a two-layer model:

1. **Clerk-based onboarding** — Merchants self-onboard via Clerk OAuth and
   receive a DISHA API key.
2. **API key authentication** — All subsequent API requests authenticate
   with the DISHA API key as a Bearer token.

## API Credential Issuance

When a merchant signs up via `POST /api/merchant/signup` with a valid
Clerk session token, the server generates a new API key and returns it
in the response:

```json
{
  "merchant_id": "merch_...",
  "device_id": "device_...",
  "api_key": "dm_live_<32-urlsafe-chars>",
  "api_key_prefix": "dm_live_XXXXXXXXXXXX",
  "tier": "starter",
  "subscription_status": "trial",
  "trial_ends_at": 1796474554,
  "daily_limit_paise": 7000000,
  "next_steps": [...]
}
```

The `api_key` value is returned **once only**. The merchant must save it
immediately in a secure server-side secret store. It cannot be retrieved
again.

## Authentication Headers

All authenticated merchant API requests must include:

```
Authorization: Bearer dm_live_<key>
```

Example:

```bash
curl -X GET https://api.disha8-2.thenitishkr.in/api/accounts \
  -H "Authorization: Bearer dm_live_abcdef1234567890"
```

## Permission Scopes

DISHA 8.2 enforces **merchant tenant isolation**. Every API request is
bound to a single merchant identity derived from the API key. A merchant
can only access:

- Their own receiving accounts
- Their own orders and checkouts
- Their own email authorizations and observer state
- Their own DAACE collections

Cross-merchant access is rejected with `HTTP 403`.

## Credential Storage Guidance

- **Store API keys server-side only.** Never embed API keys in browser
  JavaScript, mobile app source, or public repositories.
- **Encrypt at rest.** Use a secrets manager (AWS Secrets Manager,
  HashiCorp Vault, or equivalent) to store API keys.
- **Never log API keys.** Ensure application logs do not print or
  persist Authorization header values.
- **Rotate on compromise.** If an API key is suspected of exposure,
  create a new merchant and revoke the old key.

## Credential Rotation

API keys are long-lived credentials. There is no automatic rotation
endpoint. To rotate:

1. Sign up a new merchant account (or create a new API key through the
   merchant portal).
2. Update all integrations to use the new key.
3. Revoke the old key through the merchant portal or by deleting the
   old merchant record.

## Credential Revocation

Revocation is performed through the merchant portal or by deleting the
merchant record. Revoked API keys are immediately rejected with
`HTTP 401 Invalid credentials`.

## Unauthorized Request Rejection

Requests without a valid Bearer token receive:

```json
{
  "detail": "Bearer token required"
}
```
Status: `HTTP 401`

Requests with an invalid or revoked API key receive:

```json
{
  "detail": "Invalid credentials"
}
```
Status: `HTTP 401`

Requests from one merchant attempting to access another merchant's
resources receive:

```json
{
  "detail": "Cross-merchant observation rejected"
}
```
Status: `HTTP 403`

## Clerk Login vs Mailbox Consent

Clerk authentication establishes the merchant's identity with DISHA.
Mailbox consent (Gmail/Outlook OAuth) is a separate, independent
authorization for reading bank alert emails. A Clerk session does not
imply mailbox consent, and vice versa.
