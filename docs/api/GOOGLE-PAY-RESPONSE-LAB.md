# Google Pay India signed response lab (#106)

Experimental opt-in on canonical Agentic React checkout: append `?gpay_lab=1` to an existing DAACE checkout or the test checkout route. Use Android Chrome with Google Pay installed, existing authorized account details, actual registered payee name and actual bank-assigned MCC. Do not fabricate MCC or merchant identity. The documented API requires eligible merchant VPA and bank status APIs. No new provider registration or credentials were created by this change.

Browser PaymentRequest uses official Google Pay India method and exact server-owned VPA, public identity and amount. It posts the unmodified signed message to POST /api/daace/{daace_id}/google-pay-response. Backend verifies ECDSA against the published Google keys and checks VPA, amount, and reference. Response is diagnostic only, with no database mutation, payment success event, or fabricated bank RRN. The official sample is used in tests (not a live transaction). One attempt per DAACE/browser; do not make a second QR/manual payment or repeat after ambiguous result. A real callback/settlement remains under existing DAACE bank-evidence authority. Key rotation requires updating the published-key snapshot.

Official sources:
- https://developers.google.com/pay/india/api/web/intro
- https://developers.google.com/pay/india/api/web/create-payment-method
- https://developers.google.com/pay/india/api/web/googlepay-response
- https://developers.google.com/pay/india/api/web/sign-verify

Release: isolated draft PR, CI required, no automatic production claim. Actual Google Pay response availability and live funds movement are not established by tests.
