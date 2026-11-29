# Agentic Pay

Agentic Pay coordinates order creation, receiving account management, browser observations, receiver observations, workflow dispatch and reconciliation.

| Channel | Responsibility |
|---|---|
| Debit observer | Transaction-scoped browser and payer-return signals |
| Credit observer | Authorized receiver-side observations |
| Email observer | Authorized payment-related mailbox observations |
| Reconciliation | Match amount, account, transaction reference and timing; reject duplicates and ambiguity |

The ledger records evidence provenance and outcomes. Pending, expired, conflicting and unmatched transactions must remain distinguishable. Financial verification requires trustworthy evidence under an approved policy; supporting observations alone cannot establish settlement.

## Merchant callback delivery

A payment observation match can enqueue a merchant notification. Dispatch uses the
authenticated device's merchant, attempts one due notification per request, and
sends the original event fields with a stable `Idempotency-Key` across retries.
Merchants should deduplicate by that key. A notification of a match does not
assert financial verification.

Operators must approve exact HTTPS destination URLs via
`AGENTIC_CALLBACK_ALLOWED_URLS` (comma-separated) and configure the corresponding
merchant callback URL. The delivery client accepts public destinations on port
443 and does not follow redirects. Existing outbox entries without a persisted
payload are retained and rejected at dispatch instead of inventing a payload.
