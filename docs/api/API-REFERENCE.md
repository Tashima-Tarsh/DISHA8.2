# API Reference

Base URL: `https://api.disha8-2.thenitishkr.in`

All endpoints are prefixed with `/api`. All authenticated requests require
`Authorization: Bearer dm_live_<key>`.

## Authentication Endpoints

### POST /api/merchant/signup

Register a new merchant account. Requires a valid Clerk session token.

**Authentication:** Clerk session token (Bearer)

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| email | string | yes | Merchant email address |
| business_name | string | yes | Business name (2-150 chars) |
| gst_number | string | no | GST number (2-15 chars) |
| tier | string | no | Pricing tier (default: "starter") |
| monthly_volume_estimate_paise | integer | no | Estimated monthly volume in paise |

**Response (201):**

```json
{
  "merchant_id": "merch_...",
  "device_id": "device_...",
  "api_key": "dm_live_...",
  "api_key_prefix": "dm_live_XXXXXXXXXXXX",
  "tier": "starter",
  "subscription_status": "trial",
  "trial_ends_at": 1796474554,
  "daily_limit_paise": 7000000,
  "next_steps": [...]
}
```

**Errors:** 401 (invalid Clerk token), 400 (missing user_id)

---

### POST /api/merchant/clerk-callback

Clerk OAuth redirect callback. Verifies the Clerk token and returns a
merchant session.

**Authentication:** None (Clerk token in body)

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| token | string | yes | Clerk session token |

**Response (200):**

```json
{
  "session_token": "disha_session_...",
  "merchant_id": "merch_...",
  "business_name": "...",
  "tier": "starter",
  "subscription_status": "trial",
  "daily_limit_paise": 7000000,
  "can_collect": true,
  "api_key_prefix": "dm_live_XXXXXXXXXXXX"
}
```

---

### GET /api/merchant/profile

Get merchant profile by API key.

**Authentication:** DISHA API key (Bearer)

**Response (200):**

```json
{
  "merchant_id": "merch_...",
  "clerk_user_id": "...",
  "email": "merchant@example.com",
  "business_name": "...",
  "gst_number": null,
  "tier": "starter",
  "subscription_status": "trial",
  "trial_ends_at": 1796474554,
  "api_key_prefix": "dm_live_XXXXXXXXXXXX",
  "daily_limit_paise": 7000000
}
```

**Errors:** 401 (missing/invalid API key), 404 (not found)

---

## Receiving Account Endpoints

### POST /api/accounts

Register one or more UPI receiving accounts.

**Authentication:** DISHA API key (Bearer)

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| upi_id | string | yes | UPI ID (pattern: `name@domain`) |
| account_holder | string | yes | Account holder name (2-100 chars) |
| bank_name | string | yes | Bank name (1-100 chars) |
| receiving_account_number | string | yes | Account number (6-34 digits) |
| registered_mobile | string | yes | Registered mobile (10 digits) |
| account_type | string | yes | "PERSONAL" or "MERCHANT" |
| mcc | string | no | MCC code (4 digits) |

**Response (201):**

```json
{
  "registered": 1
}
```

**Errors:** 409 (account limit exceeded, duplicate UPI), 422 (invalid input)

---

### POST /api/accounts/with-email

Register a UPI account and bind its email in one transaction.

**Authentication:** DISHA API key (Bearer)

**Request body:** Same as `POST /api/accounts` plus:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| associated_email | string | yes | Bank notification email |

**Response (201):**

```json
{
  "id": "acc_...",
  "vpa": "merchant@okbank",
  "associated_email": "merchant@example.com"
}
```

---

### GET /api/accounts

List all receiving accounts for the authenticated merchant.

**Authentication:** DISHA API key (Bearer)

**Response (200):**

```json
[
  {
    "id": "acc_...",
    "vpa": "merchant@okbank",
    "holder": "Merchant Name",
    "bank": "HDFC Bank",
    "last4": "7890",
    "account_type": "MERCHANT"
  }
]
```

---

### PUT /api/upi-accounts/{account_id}/email

Associate a bank notification email with a receiving account.

**Authentication:** DISHA API key (Bearer)

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| email | string | yes | Bank notification email |

**Response (200):**

```json
{
  "associated_email": "merchant@example.com"
}
```

**Errors:** 404 (account not found), 409 (email already associated)

---

### DELETE /api/upi-accounts/{account_id}/email

Revoke email authorization for a receiving account.

**Authentication:** DISHA API key (Bearer)

**Response (204):** No content

---

## Email Authorization Endpoints

### POST /api/upi-accounts/{account_id}/email/google

Initiate Gmail OAuth2 authorization. Returns the Google authorization URL.

**Authentication:** DISHA API key (Bearer)

**Prerequisites:**
- Email must be associated with the account first
- `MERCHANT_GOOGLE_OAUTH_CLIENT_ID` and `MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET`
  must be configured on the server

**Response (200):**

```json
{
  "authorization_url": "https://accounts.google.com/o/oauth2/v2/auth?client_id=...&redirect_uri=...&response_type=code&scope=...&state=...&code_challenge=...&code_challenge_method=S256&access_type=offline&prompt=consent+select_account&login_hint=..."
}
```

**Errors:** 409 (associate email first), 400 (Gmail authorization failed), 503 (OAuth not configured)

---

### GET /api/merchant/email-observer/google/callback

Google OAuth2 callback. DISHA validates the callback state and mailbox
identity, then initializes the observer configuration.

**Authentication:** None (OAuth state cookie)

**Query parameters:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| state | string | yes | OAuth state parameter |
| code | string | yes | OAuth authorization code |

**Response:** Redirect to merchant portal with `mailbox=connected` or
`mailbox=authorization-failed`

---

### POST /api/upi-accounts/{account_id}/email/check

Check Gmail mailbox connectivity and bank alert status.

**Authentication:** DISHA API key (Bearer)

**Response (200):**

```json
{
  "connected": true,
  "last_checked_at": 1796474554,
  "bank_alert": "AUTHENTICATED_BANK_ALERT"
}
```

**Errors:** 409 (authorize Gmail first), 502 (mailbox check failed)

---

## Checkout Endpoints

### POST /api/orders

Create a checkout order for a receiving account.

**Authentication:** DISHA API key (Bearer)

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| account_id | string | yes | Receiving account ID (32 hex chars) |
| amount_minor | integer | yes | Amount in paise (100-10,000,000) |
| max_discount_minor | integer | no | Max discount in paise (0-99, default: 0) |
| shared_amount | boolean | no | Allow repeated amounts (default: false) |
| reference_checkout | boolean | no | Use reference checkout (default: false) |
| mode | string | no | "P2P" or "P2M" (default: "P2P") |
| upi_id | string | no | Explicit UPI ID (auto-routed if omitted) |

**Response (201):**

```json
{
  "id": "ord_...",
  "checkout_path": "/checkout/ord_...",
  "payable_minor": 250000,
  "discount_minor": 0,
  "upi_id": "merchant@okbank",
  "mode": "P2P"
}
```

For reference checkouts:

```json
{
  "id": "ord_...",
  "checkout_path": "https://disha8-2.thenitishkr.in/checkout/order/ord_...",
  "payable_minor": 250000,
  "discount_minor": 0,
  "upi_id": "merchant@okbank",
  "mode": "P2P",
  "payment_reference": "D8P...",
  "expires": 1796474674
}
```

**Errors:** 404 (account not found), 422 (invalid input, UPI mismatch), 409 (daily limit exceeded)

---

### GET /api/orders

List all orders for the authenticated merchant.

**Authentication:** DISHA API key (Bearer)

**Response (200):**

```json
[
  {
    "id": "ord_...",
    "amount_minor": 250000,
    "created": 1796474554,
    "expires": 1796474674,
    "status": "AWAITING_PAYMENT",
    "mode": "P2P",
    "settlement": {
      "satisfied": false,
      "state": "NOT_YET",
      "reason": "No matching live payment found."
    }
  }
]
```

---

### GET /api/checkout/{order_id}

Get checkout information for an order.

**Authentication:** None (public)

**Response (200):**

```json
{
  "id": "ord_...",
  "amount_minor": 250000,
  "original_minor": 250000,
  "discount_minor": 0,
  "expires": 1796474674,
  "upi_id": "merchant@okbank",
  "status": "PAID",
  "account_type": "MERCHANT",
  "mcc": null,
  "financially_verified": true,
  "payment_status": "PAID",
  "settlement": {
    "satisfied": true,
    "state": "SETTLED",
    "reason": "Verified payment."
  },
  "utr": "123456789012",
  "live_verification": {
    "enabled": true,
    "time_bound": true,
    "media_retained": false
  }
}
```

**Errors:** 404 (order not found), 410 (checkout expired/closed)

---

### GET /api/checkout/order/{order_id}

Get reference checkout info (public payment capability).

**Authentication:** None (public)

**Response (200):**

```json
{
  "amount_minor": 250000,
  "upi_id": "merchant@okbank",
  "expires": 1796474674,
  "payment_reference": "D8P...",
  "status": "PAID",
  "rrn": "123456789012"
}
```

**Errors:** 404 (order not found)

---

### POST /api/checkout/{order_id}/verify

Request payment verification for an order.

**Authentication:** DISHA API key (Bearer)

**Response (202):**

```json
{
  "status": "PENDING",
  "financially_verified": false,
  "payment_status": "PENDING"
}
```

---

### GET /api/checkout/{order_id}/email-observation

Get email observation status for an order.

**Authentication:** None (public)

**Response (200):**

```json
{
  "order_id": "ord_...",
  "payment_reference": "D8P...",
  "event": "EMAIL_CREDIT_OBSERVED",
  "observed": true,
  "financially_verified": false,
  "expired": false,
  "rrn": "123456789012",
  "reference": "123456789012",
  "amount_minor": 101,
  "observed_at": 1796474554
}
```

**Errors:** 404 (order not found, email test not found)

---

### POST /api/checkout/{order_id}/webauthn-challenge

Issue a WebAuthn challenge for device verification.

**Authentication:** None (public)

**Response (200):**

```json
{
  "order_id": "ord_...",
  "challenge": "...",
  "rp_id": "disha8-2.thenitishkr.in",
  "timeout_ms": 60000
}
```

---

### POST /api/checkout/{order_id}/device-integrity

Verify device integrity and WebAuthn.

**Authentication:** None (public)

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| rooted | boolean | no | Device is rooted (default: false) |
| compromised | boolean | no | Device is compromised (default: false) |
| webauthn_verified | boolean | no | WebAuthn verification (default: false) |
| platform | string | no | Device platform (max 64 chars) |

**Response (200):**

```json
{
  "verified": true,
  "order_id": "ord_..."
}
```

**Errors:** 403 (device integrity check failed), 410 (checkout expired/closed)

---

## DAACE Endpoints

### POST /api/daace/collection

Create a new DAACE collection instance with exclusive receiving-resource
ownership.

**Authentication:** DISHA API key (Bearer)

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| account_id | string | yes | Receiving account ID (32 hex chars) |
| amount_minor | integer | yes | Amount in paise |
| currency | string | no | Currency code (default: "INR") |

**Response (201):**

```json
{
  "id": "daace_...",
  "public_identity": "DISHA-XXXXXXXXXXXX",
  "merchant_id": "merch_...",
  "account_id": "acc_...",
  "amount_paise": 250000,
  "currency": "INR",
  "state": "RESERVED",
  "receiving_vpa": "merchant@okbank",
  "fencing_token": 1,
  "created_at": 1796474554
}
```

**Errors:** 404 (account not found), 409 (capacity exceeded, resource busy), 422 (invalid amount)

---

### GET /api/daace/{daace_id}

Get the current DAACE instance state.

**Authentication:** None (public)

**Response (200):**

```json
{
  "id": "daace_...",
  "public_identity": "DISHA-XXXXXXXXXXXX",
  "merchant_id": "merch_...",
  "account_id": "acc_...",
  "amount_paise": 250000,
  "currency": "INR",
  "state": "CREDIT_MATCHED",
  "receiving_vpa": "merchant@okbank",
  "bank_rrn": "123456789012",
  "amount_matched": true,
  "financially_verified": true,
  "payment_status": "PAID"
}
```

**Errors:** 404 (DAACE not found)

---

### POST /api/daace/{daace_id}/signal

Record a browser journey signal.

**Authentication:** DISHA API key (Bearer)

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| event | string | yes | Signal event type |
| client_ts | integer | no | Client timestamp |

**Response (202):**

```json
{
  "signal_id": "sig_...",
  "daace_id": "daace_...",
  "event": "checkout_opened",
  "server_ts": 1796474554
}
```

---

### POST /api/daace/{daace_id}/observe

Start the payment observation window.

**Authentication:** DISHA API key (Bearer)

**Response (202):**

```json
{
  "daace_id": "daace_...",
  "state": "OBSERVING",
  "observation_window_ends_at": 1796474614
}
```

---

### POST /api/daace/{daace_id}/close

Close a DAACE instance and release its receiving resource.

**Authentication:** DISHA API key (Bearer)

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| terminal_state | string | no | "CLOSED", "TIMEOUT", or "RECONCILIATION_REQUIRED" (default: "CLOSED") |

**Response (200):**

```json
{
  "daace_id": "daace_...",
  "state": "CLOSED",
  "closed_at": 1796474554,
  "vpa_released": true
}
```

---

### GET /api/daace/capacity/{account_id}

Get available collection capacity for a receiving account.

**Authentication:** DISHA API key (Bearer)

**Response (200):**

```json
{
  "account_id": "acc_...",
  "rolling_window_seconds": 86400,
  "collected_paise": 0,
  "reserved_paise": 250000,
  "available_capacity_paise": 6750000,
  "max_collection_paise": 7000000,
  "accepted_count": 1,
  "outstanding_reservations": 1,
  "max_successful_payments": 1000,
  "can_accept": true,
  "exclusive_owner": "daace_...",
  "checked_at": 1796474554
}
```

**Errors:** 403 (account not owned by merchant)

---

## Utility Endpoints

### GET /api/canonical-urls

Return all canonical URL mappings for the platform.

**Authentication:** None (public)

**Response (200):**

```json
{
  "environment": "production",
  "base_domain": "disha8-2.thenitishkr.in",
  "services": {
    "website": "https://disha8-2.thenitishkr.in/",
    "superadmin": "https://disha8-2.thenitishkr.in/superadmin-login",
    "merchant_portal": "https://disha8-2.thenitishkr.in/merchant-portal",
    "agent_portal": "https://disha8-2.thenitishkr.in/agent-portal",
    "support_portal": "https://support.disha8-2.thenitishkr.in/",
    "checkout": "https://disha8-2.thenitishkr.in/agenticcheckouttest",
    "receipt": "https://disha8-2.thenitishkr.in/receipt",
    "api_public": "https://api.disha8-2.thenitishkr.in/",
    "system_status": "https://status.disha8-2.thenitishkr.in/"
  },
  "contact_email": "nitish@thenitishkr.in",
  "contact_whatsapp": "+91-9142197135",
  "generated_at": 1796474554
}
```

---

### GET /api/callback/health

Return callback worker health status.

**Authentication:** None (public)

**Response (200):**

```json
{
  "pending": 0,
  "delivered": 0,
  "dead_lettered": 0
}
```

---

### GET /api

API root endpoint.

**Authentication:** None (public)

**Response (200):**

```json
{
  "service": "Agentic Pay",
  "verification": "PENDING"
}
```

## Error Codes

| Status | Code | Description |
|--------|------|-------------|
| 400 | Invalid input | Request parameters are invalid |
| 401 | Bearer token required | Missing or invalid Authorization header |
| 401 | Invalid credentials | Invalid or revoked API key |
| 401 | Clerk session expired | Clerk JWT has expired |
| 403 | Cross-merchant observation rejected | Access to another merchant's resource |
| 403 | Device revoked | Device credentials have been revoked |
| 403 | Device credential expired | Device credential has expired |
| 404 | Order not found | Order does not exist |
| 404 | DAACE not found | DAACE instance does not exist |
| 404 | Account not found | Receiving account does not exist |
| 404 | Merchant not found | Merchant does not exist |
| 409 | Account limit exceeded | Maximum 1000 accounts per merchant |
| 409 | Daily collection limit exceeded | ₹70,000 daily P2P limit reached |
| 409 | UPI already registered | UPI ID already exists for this merchant |
| 409 | Checkout expired | Order observation window has passed |
| 409 | Checkout closed | Order status is not AWAITING_PAYMENT/PENDING |
| 410 | Checkout expired | Order has expired |
| 422 | Invalid request input | Request body validation failed |
| 429 | Pairing code rate limit exceeded | Too many pairing code requests |
| 503 | Unreviewed feature not enabled | Feature requires AGENTIC_UNREVIEWED_FEATURES=1 |
| 503 | Merchant sign-in unavailable | Clerk SDK not configured |

## Idempotency

- **Callback delivery** — Callback outbox uses idempotency keys
  (`Idempotency-Key` header) to prevent duplicate delivery.
- **Credit events** — Credit event ingestion is idempotent on `event_id`.
- **Pairing codes** — Pairing codes are single-use and expire after 10 minutes.
- **Order creation** — Each order creates a unique order ID; amounts are
  never recycled for the same account.

## Rate Limits

- **Pairing codes** — Maximum 5 attempts per 5-minute window per merchant.
- **P2P daily collection** — ₹70,000 per receiving account per rolling 24h.
- **P2P transactions** — Maximum 50 transactions per UPI per 24h.
- **P2P volume** — ₹1,00,000 per UPI per 24h.

## Timeout Behavior

- **Checkout TTL** — 120 seconds from creation.
- **DAACE observation window** — 60 seconds from first copy.
- **Pairing code TTL** — 600 seconds (10 minutes).
- **Device credential TTL** — 30 days (2,592,000 seconds).
- **Device heartbeat timeout** — 90 seconds offline.

## Tenant Isolation

Every API request is bound to a single merchant identity. Resources
(accounts, orders, mailboxes, DAACE instances) are always filtered by
merchant ID. Cross-merchant access is rejected with HTTP 403.
