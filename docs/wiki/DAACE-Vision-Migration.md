# DAACE Vision migration (issue #98)

Canonical frontend: React checkout under releases/website/checkout/frontend.
Canonical backend: releases/agentic/checkout.

The existing Copy UPI ID and payment journey are retained. Copy starts the
browser's optional permission chooser synchronously with the existing click.
A payer can decline. Full-monitor sharing is rejected; select only a receipt
window or tab without sensitive information. No new manual receipt-upload or
preview step has been added. The disclosed, permissioned capture loop starts
only after the browser leaves and returns to focus, never while it is hidden
or unfocused. A single request is in flight at a time, with 2.5-second checks,
the existing DAACE deadline, and cleanup on match, sensitive-content rejection,
another loss of focus, navigation, revocation, or terminal state.

Browser-return signals and status polling continue. The DAACE-bound receipt
Vision endpoint reuses existing OCR and exact amount, recipient and reference
checks. The minimal observation verdict is not financial verification.
No raw media, raw OCR or raw reference is retained by the endpoint.
Independent authenticated bank confirmation still controls settlement.

This is not proof of Android external application capture. getDisplayMedia
requires browser support, user activation and the browser's permission chooser.
Unsupported or denied capture leaves the existing payment flow available.
CI and an actual supported-browser payment test must validate this migration.
