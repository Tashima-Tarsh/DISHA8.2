# DAACE Vision migration (issue #98)

Canonical frontend: React checkout under releases/website/checkout/frontend.
Canonical backend: releases/agentic/checkout.

The existing Copy UPI ID and payment journey are unchanged. Successful copy arms
browser visibility tracking. Leaving and returning records browser_hidden and
browser_visible signals and triggers a fresh DAACE status request. Normal polling
continues without replacing the checkout with its loading screen on every tick.

The DAACE-bound receipt Vision endpoint reuses the existing OCR and strict
amount, recipient and reference checks. It rejects expired sessions and private
content, and records only a minimal observation verdict. It cannot mark a
payer-controlled image as financially verified or dispatch a payment-success
callback.

No receipt selection, upload, extra UI or capture before payment is introduced
by this migration. The frontend does not send receipt frames automatically.
The original getDisplayMedia acquisition is blocked on browsers lacking the API;
where supported it requires a browser permission prompt and user activation.
Copying text does not authorize screen capture. A usable, consented receipt
source must be established before the endpoint can be exercised by live checkout.
This is a partial migration, not a complete observer-free payment solution.
CI success does not establish external Android app visibility or payment settlement.
