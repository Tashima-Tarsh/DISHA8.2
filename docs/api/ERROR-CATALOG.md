# Error Catalog

Complete catalog of DISHA 8.2 merchant API error codes and resolutions.

## Authentication Errors

### 401 Bearer token required

**Cause:** Request is missing the `Authorization: Bearer <token>` header.

**Resolution:** Include a valid API key in the Authorization header:
```
Authorization: Bearer dm_live_<key>
```

---

### 401 Invalid credentials

**Cause:** The API key is invalid, revoked, or does not match any
merchant record.

**Resolution:** Verify the API key is correct. If the key was revoked,
create a new merchant account or generate a new API key through the
merchant portal.

---

### 401 Clerk session expired

**Cause:** The Clerk JWT used for merchant signup has expired.

**Resolution:** Re-authenticate with Clerk and obtain a fresh session
token before calling `POST /api/merchant/signup`.

---

### 401 Invalid Clerk session

**Cause:** The Clerk token is malformed or has an invalid signature.

**Resolution:** Obtain a valid Clerk session token and retry.

---

### 403 Cross-merchant observation rejected

**Cause:** The authenticated merchant attempted to access a resource
(order, account, mailbox, DAACE) belonging to a different merchant.

**Resolution:** Use the correct API key for the merchant that owns the
resource. Each API key is bound to a single merchant tenant.

---

## Account Errors

### 404 Account not found

**Cause:** The receiving account ID does not exist, or does not belong
to the authenticated merchant.

**Resolution:** Verify the account ID is correct and belongs to your
merchant account. List your accounts via `GET /api/accounts`.

---

### 409 Account limit exceeded

**Cause:** The merchant has reached the maximum of 1,000 receiving
accounts.

**Resolution:** Delete unused accounts or contact DISHA support to
request a limit increase.

---

### 409 UPI already registered

**Cause:** The UPI ID is already registered for this merchant, or the
UPI ID is globally unique and already taken by another merchant.

**Resolution:** Use a different UPI ID, or link your device to the
existing account via `POST /api/android/register-upi` (device auth).

---

## Checkout Errors

### 404 Order not found

**Cause:** The order ID does not exist or is not accessible to the
authenticated merchant.

**Resolution:** Verify the order ID is correct and was created by your
merchant account.

---

### 410 Checkout expired

**Cause:** The order's 120-second observation window has elapsed.

**Resolution:** Create a new order via `POST /api/orders`.

---

### 410 Checkout closed

**Cause:** The order status is not `AWAITING_PAYMENT` or `PENDING`
(e.g., already PAID or closed).

**Resolution:** The order has already been processed. Retrieve its
final status via `GET /api/checkout/{order_id}`.

---

### 409 Daily collection limit exceeded

**Cause:** The P2P daily collection limit of ₹70,000 (7,000,000 paise)
has been reached for the receiving account.

**Resolution:** Wait until the next day, use P2M mode (unlimited), or
register additional receiving accounts to distribute the volume.

---

### 422 UPI ID does not match the selected receiving account

**Cause:** The `upi_id` parameter in the order request does not match
the VPA registered for the specified account.

**Resolution:** Omit the `upi_id` parameter to use the account's
registered VPA, or provide the correct UPI ID.

---

### 422 Invalid request input

**Cause:** Request body validation failed (missing fields, invalid
patterns, out-of-range values).

**Resolution:** Check the request body against the API reference schema.
Common issues:
- `amount_minor` must be between 100 and 10,000,000
- `upi_id` must match pattern `name@domain`
- `account_id` must be 32 hex characters
- `receiving_account_number` must be 6-34 digits
- `registered_mobile` must be 10 digits

---

## Email Authorization Errors

### 409 Associate a bank notification email first

**Cause:** No email is associated with the receiving account.

**Resolution:** Associate an email via
`PUT /api/upi-accounts/{account_id}/email` before requesting Gmail
authorization.

---

### 400 Gmail authorization failed

**Cause:** The Gmail OAuth credentials are invalid or the mailbox
authorization failed.

**Resolution:** Verify the Gmail account credentials and that the
Google OAuth client is configured correctly on the server.

---

### 409 Wait for active email test to expire

**Cause:** An active email test is already running on the receiving
account.

**Resolution:** Wait for the active test to expire (120 seconds) before
reconfiguring the email observer.

---

### 503 Gmail authorization is not configured

**Cause:** The server does not have `MERCHANT_GOOGLE_OAUTH_CLIENT_ID`
and `MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET` environment variables set.

**Resolution:** This is a server configuration issue. Contact DISHA
support. The merchant cannot resolve this.

---

### 502 Mailbox check failed

**Cause:** The Gmail refresh token is invalid or the mailbox check
failed.

**Resolution:** Re-authorize Gmail via
`POST /api/upi-accounts/{account_id}/email/google`.

---

## Observer Readiness Errors

### 409 Authorize Gmail before checking connectivity

**Cause:** No refresh token is stored for the mailbox.

**Resolution:** Complete the Gmail OAuth flow first via
`POST /api/upi-accounts/{account_id}/email/google`.

---

## DAACE Errors

### 404 DAACE not found

**Cause:** The DAACE ID does not exist.

**Resolution:** Verify the DAACE ID is correct.

---

### 409 Receiving resource is exclusively owned by an active DAACE

**Cause:** Another DAACE instance is currently the exclusive owner of
the receiving account.

**Resolution:** Wait for the existing DAACE to close or timeout, then
retry.

---

### 409 Requested amount exceeds available capacity

**Cause:** The requested amount exceeds the available collection
capacity (₹70,000 minus collected and reserved amounts).

**Resolution:** Request a smaller amount or wait for the rolling window
to reset.

---

### 422 Invalid authenticated bank observation

**Cause:** The bank evidence data is invalid (wrong format, missing
fields, invalid RRN, etc.).

**Resolution:** Ensure the bank evidence includes a valid 12-digit RRN,
valid evidence digest, and correct timestamps.

---

## Device Errors

### 403 Device revoked

**Cause:** The device credentials have been revoked.

**Resolution:** Pair the device again via the pairing code flow.

---

### 403 Device credential expired

**Cause:** The device credential has expired (30-day TTL).

**Resolution:** Re-pair the device to obtain new credentials.

---

### 403 Device not enrolled

**Cause:** The device is not in the ONLINE state.

**Resolution:** Ensure the device is paired and has a recent heartbeat.

---

### 429 Pairing code rate limit exceeded

**Cause:** More than 5 pairing code requests in a 5-minute window.

**Resolution:** Wait briefly before requesting a new pairing code.

---

## Rate Limit Errors

### 429 Pairing code rate limit exceeded. Try again shortly.

**Cause:** Too many pairing code requests in a short time window.

**Resolution:** Wait at least 5 minutes before requesting another
pairing code.

---

## Feature Flag Errors

### 503 Unreviewed feature is not enabled in production

**Cause:** The endpoint requires `AGENTIC_UNREVIEWED_FEATURES=1`
environment variable to be set.

**Resolution:** This is a server configuration issue. The merchant
cannot enable unreviewed features. Contact DISHA support if you need
access to these endpoints.

---

## Server Errors

### 503 Storage unavailable

**Cause:** The database is temporarily unavailable.

**Resolution:** Retry the request after a brief delay.

---

### 503 Identity service unavailable

**Cause:** Clerk authentication service is unreachable.

**Resolution:** Retry the request after a brief delay.

---

### 503 KMS signing key is not configured

**Cause:** AWS KMS key is not configured for DAACE certificate signing.

**Resolution:** This is a server configuration issue. Financial
verification still works without KMS signing; only certificate issuance
is affected.

---

## Authorization Errors

### 403 Super Admin privileges required

**Cause:** The endpoint requires Super Admin authentication.

**Resolution:** Use a Super Admin account or the merchant API endpoints
instead.

---

### 409 The Clerk login or merchant is already linked

**Cause:** The Clerk user ID or merchant ID is already bound to a
different record.

**Resolution:** Use a different Clerk account or merchant ID.

---

### 409 The Clerk login or merchant was linked concurrently

**Cause:** A concurrent request linked the same Clerk or merchant.

**Resolution:** Retry the request.

---

### 403 Invalid Super Admin token

**Cause:** The Super Admin bearer token is invalid or missing.

**Resolution:** Provide a valid `ADMIN_TOKEN` in the Authorization header.

---

## Troubleshooting Common Issues

### Authorization denial

**Symptoms:** `HTTP 401 Invalid credentials` on all API requests.

**Causes:**
- API key is wrong or expired
- API key was revoked
- Authorization header is missing or malformed

**Resolution:**
1. Verify the `Authorization: Bearer dm_live_...` header is present
2. Check the API key matches the one returned during signup
3. If revoked, create a new API key

### Expired credentials

**Symptoms:** `HTTP 401 Clerk session expired` during signup.

**Resolution:** Re-authenticate with Clerk and retry the signup request
with a fresh session token.

### Account readiness failures

**Symptoms:** `HTTP 404 Account not found` when creating an order.

**Resolution:**
1. Verify the receiving account is registered via `GET /api/accounts`
2. Confirm the account belongs to your merchant (tenant isolation)
3. Register the account via `POST /api/accounts` if missing

### Checkout errors

**Symptoms:** `HTTP 410 Checkout expired` or `HTTP 409 Daily limit exceeded`.

**Resolution:**
1. For expired checkouts: create a new order
2. For daily limit: wait for the rolling window to reset or use P2M mode

### Callback failures

**Symptoms:** Callbacks are not being received.

**Resolution:**
1. Check `GET /api/callback/health` for pending/dead-lettered callbacks
2. Verify the callback URL is configured and accessible
3. Ensure the endpoint returns HTTP 2xx for callback POST requests
4. Check the Idempotency-Key handling
