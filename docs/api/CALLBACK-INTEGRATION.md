# Callback Integration

DISHA 8.2 callback integration for merchants. Receive payment status
notifications via durable, authenticated webhooks.

## Callback Delivery

When a payment is matched and verified, DISHA enqueues a callback to the
merchant's configured callback URL. The callback contains the order
status, amount, transaction reference, and verification result.

## Callback Endpoint Configuration

Merchants configure their callback URL through the merchant portal or
via the `callback_url` field on the merchant record. The URL must:

- Use HTTPS on port 443
- Resolve to public IP addresses (not multicast, reserved, or private)
- Not include credentials (username/password) in the URL
- Not include fragments

DISHA validates the callback URL before enqueuing.

## Callback Payload

Callbacks are delivered as `POST` requests with `application/json` body:

```http
POST https://merchant.example.com/callback
Content-Type: application/json
Idempotency-Key: cb_...
X-Disha-Event: PAYMENT_MATCHED
X-Disha-Order: ord_...

{
  "event_type": "PAYMENT_MATCHED",
  "order_id": "ord_...",
  "amount_paise": 250000,
  "transaction_reference": "123456789012",
  "observation_timestamp": 1796474554,
  "payment_reference": "D8P...",
  "financially_verified": false,
  "status": "PENDING",
  "timestamp": 1796474554
}
```

For DAACE-certified callbacks:

```http
POST https://merchant.example.com/callback
Content-Type: application/json
Idempotency-Key: cb_...
X-Disha-Event: DAACE_CERTIFIED
X-Disha-Order: daace_...

{
  "event_type": "DAACE_CERTIFIED",
  "certificate_id": "cert_...",
  "daace_id": "daace_...",
  "merchant_id": "merch_...",
  "account_id": "acc_...",
  "amount_minor": 250000,
  "status": "PAID",
  "rrn": "123456789012",
  "bank_credit_timestamp": 1796474554,
  "signature": "...",
  "key_id": "...",
  "canonical_payload": "...",
  "signature_algorithm": "RSASSA_PSS_SHA_256",
  "schema_version": "1.1",
  "financially_verified": true
}
```

## Callback Authentication

Callbacks are authenticated via:

1. **Idempotency-Key header** — Unique callback ID for deduplication
2. **X-Disha-Event header** — Event type (PAYMENT_MATCHED, DAACE_CERTIFIED, etc.)
3. **X-Disha-Order header** — Order or DAACE identifier
4. **Payload hash verification** — The merchant's endpoint should verify
   the payload hash matches the expected value

DISHA signs DAACE certificates using AWS KMS (RSASSA_PSS_SHA_256). The
signature and canonical payload are included in the callback for
verification.

## Callback Retry Policy

| Parameter | Value |
|-----------|-------|
| Max attempts | 10 |
| Base delay | 5 seconds |
| Max delay | 300 seconds (5 minutes) |
| Timeout | 5 seconds per attempt |
| Backoff | Exponential (5s, 10s, 20s, ..., capped at 300s) |

If the callback endpoint returns a non-2xx status or is unreachable,
DISHA retries with exponential backoff. After 10 failed attempts, the
callback is dead-lettered.

## Callback Failure Behavior

### Successful delivery

The callback is marked as `delivered` with the delivery timestamp.

### Endpoint failure (non-2xx)

The callback is retried with exponential backoff. After max attempts,
it is dead-lettered with error `CALLBACK_DELIVERY_FAILED`.

### Invalid payload

If the payload hash doesn't match, the callback is dead-lettered
immediately with error `CALLBACK_PAYLOAD_OR_DESTINATION_REJECTED`.

### Unapproved destination

If the callback URL is not in the allowed list or fails validation,
the callback is not enqueued.

## Callback Health

Check callback status via:

```http
GET /api/callback/health
```

Response:

```json
{
  "pending": 0,
  "delivered": 0,
  "dead_lettered": 0
}
```

## Status Retrieval

Merchants can poll order status via:

```http
GET /api/checkout/{order_id}
```

Response includes settlement state:

```json
{
  "status": "PAID",
  "financially_verified": true,
  "payment_status": "PAID",
  "settlement": {
    "satisfied": true,
    "state": "SETTLED",
    "reason": "Verified payment."
  },
  "utr": "123456789012"
}
```

## Idempotency

Callback delivery is idempotent:

- Each callback has a unique ID (`cb_...`)
- The `Idempotency-Key` header prevents duplicate delivery
- Re-delivery of the same callback ID returns success without
  re-processing

## Replay Protection

- Transaction references (UTR/RRN) are consumed exactly once
- Duplicate credit events with the same `event_id` preserve previous state
- Duplicate RRNs are rejected — a second observation of the same RRN
  does not create a new payment
- Evidence consumption is tracked per order to prevent double-counting

## Distinguishing Observations from Confirmed States

DISHA API responses accurately distinguish between:

| Field | Meaning |
|-------|---------|
| `observed: true` | Bank notification was received |
| `financially_verified: true` | Payment is independently verified |
| `payment_status: "PAID"` | Payment is confirmed as paid |
| `settlement.satisfied: true` | Settlement is complete |

A bank notification (`observed: true`) does not imply payment
verification. `financially_verified` is only set when authenticated
bank-originated evidence is matched to the order.

Unrelated or ambiguous observations cannot complete incorrect orders:
- Multiple eligible checkouts for the same account+amount → ambiguous,
  no arbitrary assignment
- Customer-submitted RRNs without authenticated evidence → rejected
- Device evidence without bank correlation → observational only
