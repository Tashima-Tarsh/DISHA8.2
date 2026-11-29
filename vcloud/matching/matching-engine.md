DISHA vCloud Mobile OS — Transaction Matching Engine Design
============================================================

Purpose
-------
Define the matching engine that correlates observed credit evidence with
checkout orders. Implements strict matching rules to prevent false positives
and ambiguous payment confirmation.

Matching Fields (All Required)
------------------------------
1. Exact UTR or validated transaction reference
2. Exact amount (integer paise)
3. Correct receiving account (VPA or account number)
4. Incoming credit direction (must be "credit")
5. Successful transaction status
6. Acceptable transaction time window
7. Evidence authenticity and provenance

Matching Algorithm
------------------
For each observed credit evidence:

STEP 1 — Filter by amount (exact match)
  - Find all orders with payable_minor == evidence.amount_paise
  - If zero orders match: record as UNMATCHED (no order for this amount)
  - If one order matches: proceed to STEP 2
  - If multiple orders match: proceed to STEP 2 with candidate set

STEP 2 — Filter by receiving account (exact match)
  - From candidates, filter where order.vpa == evidence.receiver_account
  - If zero candidates: record as WRONG_ACCOUNT (amount matches, account doesn't)
  - If one candidate: proceed to STEP 3
  - If multiple candidates: proceed to STEP 3 with candidate set

STEP 3 — Filter by transaction status and direction
  - Must be "credit" direction and "success" status
  - If zero candidates: record as INVALID_STATUS
  - If one candidate: proceed to STEP 4
  - If multiple candidates: proceed to STEP 4 with candidate set

STEP 4 — Filter by transaction time window
  - Evidence timestamp must be after order creation timestamp
  - Evidence timestamp must be within order expiry window
  - If zero candidates: record as OUTSIDE_WINDOW
  - If one candidate: MATCH — proceed to callback
  - If multiple candidates: AMBIGUOUS (do not consume evidence)

Ambiguity Handling
------------------
When multiple orders remain indistinguishable after all matching fields:
- Retain the credit evidence (do not consume)
- Return AMBIGUOUS or REVIEW_REQUIRED state
- Do NOT use FIFO, nearest timestamp, or arbitrary selection
- Flag for manual review
- Evidence remains available for subsequent correlation attempts

Duplicate Detection
-------------------
- Each evidence has a unique evidence_id (SHA-256 of canonical JSON)
- Processed evidence digests are stored in a dedup set
- Duplicate evidence (same digest) is rejected immediately
- Same UTR observed via multiple channels = one logical credit
- Callback is sent only once per matched order

Single Callback Rule
--------------------
- Only the first evidence source satisfying complete verification policy
  creates the logical observed-credit callback
- Additional channel observations of the same credit do not generate
  duplicate callbacks
- Conflicting evidence is recorded and reconciliation is initiated

Database Constraints
--------------------
- UNIQUE constraint on transaction_reference per merchant
- UNIQUE constraint on (order_id, evidence_digest) in evidence table
- Foreign key from evidence to order
- Append-only evidence ledger (no deletions, no updates)
- Atomic evidence consumption (transaction boundary)

State Machine
-------------
Order states:
  CREATED -> AWAITING_PAYMENT -> OBSERVATION_RECEIVED ->
  CREDIT_OBSERVED -> OBSERVATION_MATCHED -> FINANCIALLY_VERIFIED
  (terminal states: AMBIGUOUS, REVIEW_REQUIRED, EXPIRED, FAILED)

Worker constraints:
- Workers cannot independently authorize financial settlement
- FINANCIALLY_VERIFIED requires complete matching pipeline
- Multiple agents agreeing does NOT collapse to settlement

Callback Delivery
-----------------
- Durable transactional outbox (callback_outbox table)
- Bounded retries with exponential backoff
- Dead-letter handling after max attempts
- Signed payloads with timestamp and replay protection
- Idempotent delivery (unique event IDs)
- Tenant-authorized callback destinations
- SSRF protection on callback URLs

Target Latency
--------------
- Callback within 120 seconds of checkout creation (when evidence arrives in time)
- Separate measurement of end-to-end vs internal processing latency

Research Status
---------------
[2026-11-29] Matching engine architecture documented.
   - 7-step matching algorithm defined
   - Ambiguity handling rules specified
   - Duplicate detection via evidence digest
   - Single callback rule defined
   - Database constraints identified
   - State machine documented
   - 120-second callback SLA specified
   - Implementation pending
