# Owner telemetry and merchant mailbox setup

Tracked in [issue #79](https://github.com/Tashima-Tarsh/DISHA8.2/issues/79).

## AWS telemetry

The Agentic service requests the dedicated role defined in
`releases/agentic/infra/aws/production-monitoring.json`. The template grants inventory and
billing reads. It leaves the DAACE signing role and KMS policy untouched. Before enabling
the production repository variable `PROD_MONITORING_ROLE_ARN`, verify that the existing
workload can assume the new role under its current restrictions. If an explicit deny blocks
assumption, keep the deny and use an independently authorized telemetry workload.

Verify owner authentication and each AWS source after release. Billing returns gross and
credit-adjusted cost in the currency reported by AWS. Inventory can be partial if a source
fails. The cost dashboard uses cached queries.

## Merchant mailbox

Use the existing production merchant portal and register the exact authorized UPI account.
The OAuth client must be configured for the Gmail API and this exact callback URL:
`https://merchant.disha8-2.thenitishkr.in/api/merchant/email-observer/google/callback`.

- `MERCHANT_GOOGLE_OAUTH_CLIENT_ID` identifies the server-side OAuth client.
- `MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET` must be injected as a production runtime secret.
- `MERCHANT_GOOGLE_BANK_SENDERS` lists approved exact bank notification addresses.

The production workflow uses repository variables `PROD_MERCHANT_GOOGLE_CLIENT_ID`,
`PROD_MERCHANT_GOOGLE_BANK_SENDERS`, and `PROD_MERCHANT_GOOGLE_SECRET_ARN`
as a complete configuration set. The last value is the AWS Secrets Manager ARN, never
the secret value. The existing ECS execution role needs read access to this exact secret.

The merchant saves the associated email and authorizes Gmail read access through Google.
A mailbox check confirms the signed-in Gmail account. The optional recent-alert check
requires the existing bank DKIM, recipient, and credit parsing controls plus SPF and DMARC
results protected by Google's validated ARC seal. Messages without that evidence fail the
recent-alert check. This check does not settle a payment or send a callback. With the approved sender list
and both OAuth settings present, the merchant observer polls connected mailboxes and
stores deduplicated observations only when the bank-signed body names the exact registered
VPA. One bank email can enter financial verification when the signed body also names the
exact active checkout reference, the amount and time window match, and the RRN remains
unused. If the bank omits the payment note, the email remains an observation. The merchant
must have an approved callback destination. Live acceptance requires mailbox consent and
real bank notifications.

The existing DAACE certified callback carries the authoritative verification result with
the KMS signature and fields needed to reconstruct the signed certificate. Receivers should
validate the signature against the authorized DAACE key and deduplicate by callback ID.
