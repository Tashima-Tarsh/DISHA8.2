# Agentic Pay

Agentic Pay coordinates order creation, receiving account management, browser observations, receiver observations, workflow dispatch and reconciliation.

| Channel | Responsibility |
|---|---|
| Debit observer | Transaction-scoped browser and payer-return signals |
| Credit observer | Authorized receiver-side observations |
| Email observer | Authorized payment-related mailbox observations |
| Reconciliation | Match amount, account, transaction reference and timing; reject duplicates and ambiguity |

The ledger records evidence provenance and outcomes. Pending, expired, conflicting and unmatched transactions must remain distinguishable. Financial verification requires trustworthy evidence under an approved policy; supporting observations alone cannot establish settlement.
