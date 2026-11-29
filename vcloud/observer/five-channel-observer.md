DISHA vCloud Mobile OS — Five-Channel Payment Observer Design
==============================================================

Purpose
-------
Define the architecture for observing UPI payment events across five independent
channels on DISHA vCloud Mobile OS devices. All observations are normalized into
a common evidence structure for transaction matching.

Five Observation Channels
-------------------------
1. Google Pay — NotificationListenerService + AccessibilityService
2. PhonePe — NotificationListenerService
3. Gmail — NotificationListenerService (restricted to payment-related messages)
4. Bank credit SMS — Telephony.Sms (SMS_RECEIVED broadcast)
5. Authorized bank account transaction history — Bank API (user-authorized)

Common Evidence Structure
-------------------------
{
  "evidence_id": "ev_<sha256>",
  "agent_id": "<agent-uuid>",
  "device_id": "<device-uuid>",
  "source": "google_pay | phonepe | gmail | sms | bank_api",
  "receiver_account": "<vpa-or-account-number>",
  "transaction_reference": "<utr-or-txn-ref>",
  "amount_paise": <integer>,
  "transaction_direction": "credit | debit",
  "transaction_status": "success | failed | pending",
  "transaction_timestamp": "<iso-8601>",
  "observation_timestamp": "<iso-8601>",
  "evidence_digest": "<sha256-of-evidence>",
  "validation_outcome": "validated | rejected | ambiguous"
}

Channel 1: Google Pay
---------------------
- Source: com.google.android.apps.nbu.paisa.user notifications
- Access method: NotificationListenerService (authorized package)
- Parsed fields: payee VPA, amount, UTR, transaction status, timestamp
- Trust level: high (direct app notification)
- Constraints: Only processes credit events; debits are ignored

Channel 2: PhonePe
------------------
- Source: com.phonepe.app notifications
- Access method: NotificationListenerService (authorized package)
- Parsed fields: payee VPA, amount, UTR, transaction status, timestamp
- Trust level: high (direct app notification)
- Constraints: Only processes credit events; debits are ignored

Channel 3: Gmail (Payment Notifications Only)
---------------------------------------------
- Source: com.google.android.gm notifications
- Access method: NotificationListenerService (authorized package)
- Filter: Sender domain must be authorized payment sender (bank, UPI app)
- Parsed fields: Amount, reference number, date, merchant name
- Trust level: medium (email can be spoofed; sender validation required)
- Constraints: Only payment-related messages processed; unrelated emails ignored

Channel 4: Bank Credit SMS
--------------------------
- Source: Telephony SMS_RECEIVED broadcast
- Access method: SMS_RECEIVED permission (authorized app)
- Parsed fields: Amount, account last-4, reference, date/time
- Trust level: medium-high (SMS from bank shortcode)
- Constraints: Only credit SMS processed; debits and OTPs ignored

Channel 5: Bank Account Transaction History
-------------------------------------------
- Source: User-authorized bank API (PSP integration)
- Access method: OAuth 2.0 / consent-based API access
- Parsed fields: Transaction reference, amount, direction, status, timestamp
- Trust level: highest (direct bank system of record)
- Constraints: Requires user consent; rate-limited by bank API

Evidence Normalization
----------------------
All channel observations are normalized to the common evidence structure:
1. Amount converted to integer paise (minor currency units)
2. Transaction reference validated against UTR format
3. Receiver account associated with authorized agent VPA
4. Evidence digest computed (SHA-256 of canonical evidence JSON)
5. Validation outcome determined by matching engine

Duplicate Detection
-------------------
- Evidence digest (SHA-256) prevents duplicate processing
- Same UTR + same amount + same receiver = duplicate (ignored)
- Cross-channel deduplication: same credit observed via multiple channels counts as one

Security Constraints
--------------------
- NO OTPs, PINs, UPI PINs, or complete notification content transmitted
- Only payment-related fields extracted (amount, reference, VPA, status, timestamp)
- Gmail access restricted to authorized payment sender domains
- Unrelated private messages are never collected
- All evidence is stored in encrypted persistent storage
- Evidence ledger is append-only (immutable audit trail)

Research Status
---------------
[2026-11-29] Channel architecture documented.
   - All five channels identified with access methods
   - Common evidence structure defined
   - Duplicate detection via SHA-256 digest specified
   - Security constraints documented (no OTP/PIN collection)
   - Implementation pending — awaiting build environment
