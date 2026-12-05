# Checkout Integration

DISHA 8.2 checkout integration for merchants. Create checkout orders,
collect UPI payments, and verify payment status programmatically.

## Checkout Creation

### Create an order

`POST /api/orders`

**Authentication:** DISHA API key (Bearer)

**Request body:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| account_id | string | yes | Receiving account ID (32 hex chars) |
| amount_minor | integer | yes | Amount in paise (100–10,000,000) |
| max_discount_minor | integer | no | Max discount in paise (0–99, default: 0) |
| shared_amount | boolean | no | Allow repeated amounts (default: false) |
| reference_checkout | boolean | no | Use reference checkout (default: false) |
| mode | string | no | "P2P" or "P2M" (default: "P2P") |
| upi_id | string | no | Explicit UPI ID (auto-routed if omitted) |

**Example:**

```bash
curl -X POST https://api.disha8-2.thenitishkr.in/api/orders \
  -H "Authorization: Bearer dm_live_..." \
  -H "Content-Type: application/json" \
  -d '{
    "account_id": "acc_...",
    "amount_minor": 250000,
    "mode": "P2M"
  }'
```

**Response (201):**

```json
{
  "id": "ord_...",
  "checkout_path": "/checkout/ord_...",
  "payable_minor": 250000,
  "discount_minor": 0,
  "upi_id": "merchant@okbank",
  "mode": "P2M"
}
```

## Preservation of Requested Amounts

DISHA preserves the exact requested amount. The `amount_minor` field in
the order request is stored as `original_minor` in the checkout response.
If a discount applies, `discount_minor` shows the difference between
`original_minor` and `payable_minor`.

Amounts are stored as integer paise to avoid floating-point errors:
- ₹1.00 = 100 paise
- ₹2,500.00 = 250,000 paise
- ₹70,000.00 = 7,000,000 paise

## Supported Repeated Payment Amounts

By default, each order amount is reserved and cannot be reused for
another order on the same account. This prevents amount reuse attacks.

To allow repeated amounts (e.g., for subscription or recurring
collections), set `shared_amount: true`:

```json
{
  "account_id": "acc_...",
  "amount_minor": 10000,
  "shared_amount": true
}
```

Shared amounts are **observational only** — they do not establish
independent order-to-payment binding. The settlement state is:

```json
{
  "satisfied": false,
  "state": "ORDER_NOT_ELIGIBLE",
  "reason": "Awaiting independently correlated payment evidence."
}
```

## Applicable Transaction Limits

| Limit | Value | Scope |
|-------|-------|-------|
| Minimum amount | ₹1.00 (100 paise) | Per order |
| Maximum amount | ₹1,00,000 (10,000,000 paise) | Per order |
| P2P daily collection | ₹70,000 (7,000,000 paise) | Per receiving account per rolling 24h |
| P2P transactions | 50 per UPI per 24h | Per UPI ID |
| P2P volume | ₹1,00,000 per UPI per 24h | Per UPI ID |
| P2M daily collection | Unlimited | Per receiving account |

If a P2P order would exceed the daily collection limit, DISHA
automatically converts it to a reference checkout (amount is preserved,
but payment binding is observational only).

## Account Readiness Requirements

Before creating a checkout, the receiving account must:

1. Be registered via `POST /api/accounts` or `POST /api/accounts/with-email`
2. Have an active VPA (UPI ID)
3. Not have exceeded the 1,000 account limit per merchant

If the account is not found or not owned by the merchant, the API returns
`HTTP 404 Account not found`.

## Checkout URL Generation

### Standard checkout

The `checkout_path` field provides a relative path:

```
/checkout/ord_...
```

The merchant's application should redirect the customer to:

```
https://disha8-2.thenitishkr.in/checkout/ord_...
```

### Reference checkout

For reference checkouts, a full URL is provided:

```json
{
  "checkout_path": "https://disha8-2.thenitishkr.in/checkout/order/ord_...",
  "payment_reference": "D8P..."
}
```

The `payment_reference` is a public correlation reference (distinct from
the checkout capability) used for bank alert matching.

## Checkout Expiry

All checkouts expire after 120 seconds (CHECKOUT_TTL_SECONDS). After
expiry:

- The order status transitions to a terminal state
- The public payment capability is expired (not the accounting record)
- `GET /api/checkout/{order_id}` returns `HTTP 410 Checkout expired`
- The order record remains for accounting purposes

## Idempotent Request Handling

### Order creation

Each `POST /api/orders` request creates a new order with a unique order
ID (`secrets.token_hex(24)` = 48 hex chars). Amounts are reserved per
order and never recycled automatically, including for expired orders.

### Callback delivery

Callback delivery uses idempotency keys (`Idempotency-Key` header) to
prevent duplicate delivery. Each callback is delivered at most once.

### Credit events

Credit event ingestion is idempotent on `event_id`. Re-delivery of the
same event preserves the previous state.

## Correct Merchant Association

All orders are bound to the authenticated merchant's tenant. The
`merchant_id` is derived from the API key and enforced through tenant
isolation. A merchant cannot create orders for another merchant's
accounts.

## Duplicate and Ambiguous Transaction Protection

### Amount ambiguity

If multiple orders on the same account have the same amount, DISHA does
not arbitrarily assign payment to any order. The settlement state
remains `PENDING` until an unambiguous match is found.

```json
{
  "satisfied": false,
  "state": "PENDING",
  "reason": "No matching live payment found."
}
```

### Duplicate evidence

Bank evidence (UTR/RRN) is consumed exactly once. A second observation
of the same RRN is rejected as a duplicate:

```json
{
  "state": "duplicate",
  "matched_daace_id": null
}
```

### Cross-merchant protection

Credit events are bound to the receiving account's merchant. A credit
event for another merchant's account is rejected:

```json
{
  "state": "OBSERVATION_RECEIVED",
  "matched_order_id": null
}
```

### Payment safeguards

DISHA does not remove payment safeguards to eliminate API errors:

1. **Device evidence is observational only** — never sets
   `financially_verified` or `PAID`
2. **Customer-submitted evidence (camera OCR, screenshots) is rejected** —
   only server-side bank-originated evidence establishes payment
3. **Certificate signing is separate from financial verification** —
   KMS outage does not negate a verified credit
4. **Administrative closure cannot manufacture payments** — closing a
   DAACE without a match does not set `financially_verified`

## Checkout Flow Summary

1. Merchant creates order via `POST /api/orders`
2. Customer pays through UPI to the displayed VPA
3. DISHA observes the bank credit (email observer or Android observer)
4. DISHA matches the credit to the order (exact account + amount + RRN)
5. DISHA establishes `financially_verified = true` and `payment_status = PAID`
6. Merchant retrieves status via `GET /api/checkout/{order_id}`
7. Merchant receives callback (if callback URL is configured)
