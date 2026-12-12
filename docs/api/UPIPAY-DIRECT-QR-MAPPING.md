# UPIPay direct QR mapping (issue #104)

Reviewed upstream: [iamrobinsharaya/upipay@8cb7267](https://github.com/iamrobinsharaya/upipay/tree/8cb7267d53f730d384d129910a8f01accc48009d), MIT. This patch is an independently written direct-URI implementation using the existing qrcode dependency, not a new SDK dependency.

| UPIPay function | DISHA canonical mapping | Decision |
| --- | --- | --- |
| buildUPIUri / generateUPIQR | website frontend src/lib/directUpiUri.ts, pages/Checkout.tsx and pages/ReferenceCheckout.tsx | use direct URI pattern only |
| vpa, amount (rupees), orderId, note | receiving_vpa/upi_id, amount_paise/amount_minor (integer paise), public_identity/payment_reference | amount serialized exactly; public reference in tr and tn |
| pn / mc / mode | no authoritative merchant name/MCC in current responses; mode=04 is intent initiation, not an amount lock | no fabricated fields; preserve existing direct QR behavior |
| buildIntentLinks | existing manual VPA copy/QR UX | not enabled |
| PhonePe/Paytm createPayment/checkStatus/verifyWebhook/createRefund | outside no-provider-API design | excluded |
| amount checks / replay protection / logging | Agentic backend authenticated bank evidence, exact amount and receiving account, RRN consumption, callback outbox | keep existing authority, no browser-derived success |

Reference order: GET /api/checkout/order/{order_id} supplies a distinct D8P public reference; do not encode the private checkout capability. DAACE: GET /api/daace/{daace_id} supplies DISHA public_identity. The bank email parser must actually receive the exact signed reference for automated correlation; neither tr nor tn guarantees bank/app preservation. This patch cannot substitute for real financial verification.

Tests: npm run test:upi-uri; existing npm run build invokes prebuild. Verify app scanning on approved payer devices, exact amount, correct account and reference in genuine signed bank notification, duplicate rejection, timeout and callback latency before release. A missing or altered reference must not authorize settlement. No live test or production deployment is claimed by this patch.
