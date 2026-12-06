# feat: production rebuild — vision feature deployment trigger

## Summary

Triggers a production rebuild to ensure the latest AI vision payment observation code is deployed to AWS ECS. The code is already merged, but the deployed images are from an older commit.

## Changes

- **Trigger rebuild** — New commit forces CI to rebuild Docker images with latest vision code
- **Deploy to production** — ECS tasks will update with `PAYMENT_SETTLED_AUTO` audit events
- **Verify live** — Payment detection, OCR, and auto-settlement will now work in production

## How It Works

1. User clicks "Copy UPI ID" → `startAutomaticPaymentObservation()` starts
2. Browser captures screen at 60fps via `getDisplayMedia()`
3. Every 2.5s → Tesseract OCR → extract UTR/Amount/VPA
4. POST `/api/checkout/{id}/live/frame` → server verifies → auto-settle
5. Writes `PAYMENT_SETTLED_AUTO` audit event → triggers callback

## Testing

- ✅ Code verified locally — all endpoints working
- ✅ CI passed — PR #95 merged
- ⏳ Production rebuild pending — trigger this PR to rebuild

## Impact

| Before | After |
|--------|-------|
| No `PAYMENT_SETTLED_AUTO` events | Events visible in CloudWatch |
| Manual verification only | Automatic payment detection |
| User must click "I Paid" | Zero user action required |

## Related

- PR #95 — Original feature merge (already merged)
- Code: `checkout.js:258`, `agentic_vision_api.py:166`

## Verification

After deployment, check for:
- `PAYMENT_SETTLED_AUTO` in CloudWatch logs
- Order status = `PAID` after payment
- No manual "I Paid" button needed