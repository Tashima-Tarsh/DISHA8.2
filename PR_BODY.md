## Summary

Implements fully automated AI vision payment observation with zero user action required after copying the UPI ID.

## Changes

- `checkout.js`: `startAutomaticPaymentObservation()` — auto-screenshare after clipboard copy
- `agentic_vision_api.py`: `/live/frame` endpoint for continuous OCR reception  
- `agentic_api.py`: `checkout_observation()` helper

## How It Works

1. User clicks "Copy UPI ID" → clipboard API triggers observation
2. Browser captures entire screen at 60fps (silent, no UI prompt)
3. Every 2.5s: frame → OCR (Tesseract) → extract UTR/Amount/VPA
4. Auto-settlement via `/live/frame` → verifies VPA + amount + UTR → PAID
5. 60s window with duplicate prevention

## Testing

1. Create order → POST `/api/orders`
2. Start observation → POST `/api/checkout/{id}/live/frame` with image
3. If `decision="VISUAL_SUCCESS"` → auto-settlement → `status="PAID"`

## Key Features

- Zero user clicks after clipboard copy
- 60fps silent capture (requestAnimationFrame)
- Continuous OCR every 2.5s
- Auto-settlement within 60s window
- No bank/PSP APIs needed
- No email/SMS required