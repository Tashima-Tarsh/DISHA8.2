# Merchant Onboarding

Complete API integration journey for DISHA 8.2 merchants.

## Integration Journey

### Step 1: Super Admin creates merchant

A Super Admin creates the merchant record through the Super Admin portal
or the `POST /api/owner/merchants` endpoint (owner-only). The merchant
record includes the business name and an initial API token.

### Step 2: Clerk invitation is delivered

The merchant completes Clerk OAuth signup. DISHA verifies the Clerk JWT
and binds the Clerk user identity to the merchant record through
`merchant_clerk_bindings`.

### Step 3: Merchant completes account activation

The merchant signs up via `POST /api/merchant/signup` with:

- Valid Clerk session token (Bearer)
- Business email
- Business name
- Optional GST number
- Tier selection (default: starter)
- Monthly volume estimate

The response includes the merchant's DISHA API key, which must be saved
immediately.

### Step 4: Merchant receives authorized API access

With the API key, the merchant can call all authenticated merchant
endpoints. The API key is bound to the merchant identity and enforces
tenant isolation.

### Step 5: Merchant securely obtains scoped API credentials

The API key (`dm_live_...`) is the merchant's credential for all API
calls. It is scoped to the merchant's tenant and cannot access other
merchants' resources.

### Step 6: Merchant integrates DISHA into their application

The merchant's backend integrates with DISHA to:

1. Register receiving accounts (UPI IDs)
2. Associate bank notification emails
3. Authorize Gmail/Outlook for payment observation
4. Create checkouts for customers
5. Verify payment status

## Receiving Account Registration

### Register a receiving account

`POST /api/accounts`

Register one or more UPI receiving accounts for the merchant. Each
account includes the UPI ID, account holder name, bank name, account
number (last 4 stored), registered mobile, and account type.

```json
POST /api/accounts
Authorization: Bearer dm_live_...

[
  {
    "upi_id": "merchant@okbank",
    "account_holder": "Merchant Name",
    "bank_name": "HDFC Bank",
    "receiving_account_number": "1234567890",
    "registered_mobile": "9191421971",
    "account_type": "MERCHANT",
    "mcc": "0000"
  }
]
```

Response:

```json
{
  "registered": 1
}
```

### Register account with associated email

`POST /api/accounts/with-email`

Register a UPI account and bind its bank notification email in a single
tenant-scoped transaction:

```json
POST /api/accounts/with-email
Authorization: Bearer dm_live_...

{
  "upi_id": "merchant@okbank",
  "account_holder": "Merchant Name",
  "bank_name": "HDFC Bank",
  "receiving_account_number": "1234567890",
  "registered_mobile": "9191421971",
  "account_type": "MERCHANT",
  "associated_email": "merchant@example.com"
}
```

Response:

```json
{
  "id": "acc_...",
  "vpa": "merchant@okbank",
  "associated_email": "merchant@example.com"
}
```

### List registered accounts

`GET /api/accounts`

Returns all receiving accounts for the authenticated merchant:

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

## Associated Email Registration

### Associate email with account

`PUT /api/upi-accounts/{account_id}/email`

Bind a bank notification email to a receiving account:

```json
PUT /api/upi-accounts/acc_.../email
Authorization: Bearer dm_live_...

{
  "email": "merchant@example.com"
}
```

Response:

```json
{
  "associated_email": "merchant@example.com"
}
```

## Official Email Authorization

### Initiate Gmail authorization

`POST /api/upi-accounts/{account_id}/email/google`

Returns the Google OAuth authorization URL. The merchant's mailbox owner
opens this URL to complete provider sign-in and consent:

```json
POST /api/upi-accounts/acc_.../email/google
Authorization: Bearer dm_live_...

{
  "authorization_url": "https://accounts.google.com/o/oauth2/v2/auth?..."
}
```

### Google OAuth callback

`GET /api/merchant/email-observer/google/callback`

DISHA validates the callback state and authorized mailbox identity,
then initializes the observer configuration. The merchant's application
displays the result.

### Check mailbox connectivity

`POST /api/upi-accounts/{account_id}/email/check`

Verifies Gmail connectivity and bank alert status:

```json
{
  "connected": true,
  "last_checked_at": 1796474554,
  "bank_alert": "AUTHENTICATED_BANK_ALERT"
}
```

### Disconnect email

`DELETE /api/upi-accounts/{account_id}/email`

Revokes the email authorization and clears all credentials.

## Observer Readiness

`GET /api/checkout/{order_id}/email-observation`

Returns the email observation status for an order:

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

## Checkout Availability

Once a receiving account is registered and email authorization is
complete, the merchant can create checkouts via `POST /api/orders`.

## Supported Email Providers

DISHA 8.2 supports Gmail and Google Workspace via official OAuth2.
Outlook and Microsoft 365 support requires separate OAuth configuration
(`MERCHANT_GOOGLE_OAUTH_CLIENT_ID`, `MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET`,
`MERCHANT_GOOGLE_BANK_SENDERS`).
