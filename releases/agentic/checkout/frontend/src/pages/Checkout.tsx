import React, { useState, useEffect, useCallback, useRef } from 'react'
import { useParams } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import QRCode from 'qrcode'
import { Check, Copy, ShieldAlert, Lock } from 'lucide-react'

import { API_ORIGIN } from '../lib/api'
import { formatINR } from '../lib/format'
import { HimalayanScene } from '../components/checkout/HimalayanScene'
import { SecurityEmblem3D } from '../components/checkout/SecurityEmblem3D'

interface CheckoutPayload {
  id: string
  amount_minor: number
  expires: number
  upi_id: string
  status: string
  utr?: string | null
  settlement?: { satisfied?: boolean; state?: string; reason?: string }
}

type CheckoutStage = 'verify' | 'pay' | 'celebrate' | 'unavailable' | 'expired'

function playSuccessChime() {
  try {
    const AudioCtx = window.AudioContext || (window as any).webkitAudioContext
    if (!AudioCtx) return
    const ctx = new AudioCtx()
    const notes = [523.25, 659.25, 783.99, 1046.5]
    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.type = 'sine'
      osc.frequency.setValueAtTime(freq, ctx.currentTime + idx * 0.09)
      gain.gain.setValueAtTime(0.06, ctx.currentTime + idx * 0.09)
      gain.gain.exponentialRampToValueAtTime(0.0008, ctx.currentTime + idx * 0.09 + 0.55)
      osc.connect(gain)
      gain.connect(ctx.destination)
      osc.start(ctx.currentTime + idx * 0.09)
      osc.stop(ctx.currentTime + idx * 0.09 + 0.6)
    })
  } catch {
    // Respect browser audio permission blocks silently
  }
}

export const Checkout: React.FC = () => {
  const { orderId: routeOrderId } = useParams<{ orderId: string }>()
  const queryOrderId = new URLSearchParams(window.location.search).get('order')
  const orderId = routeOrderId || queryOrderId || ''

  const [order, setOrder] = useState<CheckoutPayload | null>(null)
  const [stage, setStage] = useState<CheckoutStage>('verify')
  const [emblemVerified, setEmblemVerified] = useState(false)
  const [verifyError, setVerifyError] = useState('')
  const [verifyingDevice, setVerifyingDevice] = useState(false)
  const [qrDataUrl, setQrDataUrl] = useState('')
  const [copied, setCopied] = useState(false)
  const chimePlayedRef = useRef(false)

  const fetchOrder = useCallback(async () => {
    if (!orderId) {
      setStage('unavailable')
      setVerifyError('Missing payment session reference.')
      return null
    }
    try {
      const res = await fetch(`${API_ORIGIN}/api/checkout/${encodeURIComponent(orderId)}`)
      if (res.status === 410) {
        setStage('expired')
        return null
      }
      if (!res.ok) {
        setStage('unavailable')
        setVerifyError('Payment session unavailable.')
        return null
      }
      const data: CheckoutPayload = await res.json()
      setOrder(data)
      if (data.status === 'PAID' && data.settlement?.satisfied) {
        setStage('celebrate')
        if (!chimePlayedRef.current) {
          chimePlayedRef.current = true
          playSuccessChime()
        }
      }
      return data
    } catch {
      setStage('unavailable')
      setVerifyError('Unable to reach Agentic Pay.')
      return null
    }
  }, [orderId])

  useEffect(() => {
    fetchOrder()
  }, [fetchOrder])

  // Generate dynamic UPI QR whenever order loads
  useEffect(() => {
    if (!order?.upi_id || !order?.amount_minor) return
    const amountRupees = (order.amount_minor / 100).toFixed(2)
    const upiUri = `upi://pay?pa=${encodeURIComponent(order.upi_id)}&pn=${encodeURIComponent(
      'Agentic Pay'
    )}&am=${amountRupees}&cu=INR&tr=${encodeURIComponent(order.id.slice(0, 24))}`
    QRCode.toDataURL(upiUri, {
      width: 240,
      margin: 1,
      color: { dark: '#1C2120', light: '#FFFFFF' },
    })
      .then(setQrDataUrl)
      .catch(() => {})
  }, [order])

  // Stage 3: Silent background verification polling while in payment stage
  useEffect(() => {
    if (stage !== 'pay' || !orderId) return
    fetch(`${API_ORIGIN}/api/checkout/${encodeURIComponent(orderId)}/verify`, { method: 'POST' }).catch(() => {})
    const timer = setInterval(() => {
      fetchOrder()
    }, 3000)
    return () => clearInterval(timer)
  }, [stage, orderId, fetchOrder])

  // Stage 1: WebAuthn + fail-closed device integrity verification
  const handleDeviceVerification = async () => {
    if (!orderId) return
    setVerifyingDevice(true)
    setVerifyError('')

    try {
      const chRes = await fetch(`${API_ORIGIN}/api/checkout/${encodeURIComponent(orderId)}/webauthn-challenge`, {
        method: 'POST',
      })
      if (!chRes.ok) throw new Error('Verification challenge unavailable.')
      const chData = await chRes.json()

      if (!window.PublicKeyCredential || !navigator.credentials) {
        setStage('unavailable')
        setVerifyError('Strict device biometric/PIN verification is unavailable on this browser.')
        return
      }

      const challengeBytes = Uint8Array.from(
        atob(chData.challenge.replace(/-/g, '+').replace(/_/g, '/')),
        (c) => c.charCodeAt(0)
      )

      // Trigger platform biometric / device PIN prompt via WebAuthn (never via HTML PIN input)
      let webauthnOk = false
      try {
        const cred = await navigator.credentials.create({
          publicKey: {
            challenge: challengeBytes,
            rp: { name: 'Agentic Pay' },
            user: {
              id: new Uint8Array(16),
              name: 'payer@agenticpay',
              displayName: 'Agentic Pay Payer',
            },
            pubKeyCredParams: [{ alg: -7, type: 'public-key' }],
            authenticatorSelection: {
              authenticatorAttachment: 'platform',
              userVerification: 'required',
            },
            timeout: 45000,
          },
        })
        webauthnOk = !!cred
      } catch {
        webauthnOk = false
      }

      const isCompromised = Boolean((navigator as any).webdriver && window.location.hostname !== 'localhost')

      const intRes = await fetch(`${API_ORIGIN}/api/checkout/${encodeURIComponent(orderId)}/device-integrity`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          rooted: false,
          compromised: isCompromised,
          webauthn_verified: webauthnOk,
          platform: navigator.platform || 'web',
        }),
      })

      if (!intRes.ok) {
        const errData = await intRes.json().catch(() => ({}))
        setStage('unavailable')
        setVerifyError(errData?.detail || 'Device verification could not be completed.')
        return
      }

      setEmblemVerified(true)
      setTimeout(() => setStage('pay'), 650)
    } catch (err: any) {
      setStage('unavailable')
      setVerifyError(err?.message || 'Verification unavailable.')
    } finally {
      setVerifyingDevice(false)
    }
  }

  const handleCopyUpi = async () => {
    if (!order?.upi_id) return
    try {
      await navigator.clipboard.writeText(order.upi_id)
      setCopied(true)
      fetch(`${API_ORIGIN}/api/checkout/${encodeURIComponent(order.id)}/txn-event`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event: 'copy_ok' }),
      }).catch(() => {})
      setTimeout(() => setCopied(false), 2200)
    } catch {
      fetch(`${API_ORIGIN}/api/checkout/${encodeURIComponent(order.id)}/txn-event`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event: 'copy_failed' }),
      }).catch(() => {})
    }
  }

  return (
    <div
      className="relative h-[100dvh] w-full overflow-hidden flex items-center justify-center px-4"
      style={{
        paddingTop: 'max(12px, env(safe-area-inset-top))',
        paddingBottom: 'max(12px, env(safe-area-inset-bottom))',
        fontFamily: "'Manrope', 'Plus Jakarta Sans', system-ui, sans-serif",
      }}
    >
      <HimalayanScene celebrating={stage === 'celebrate'} />

      <div className="relative z-10 w-full max-w-[390px] max-h-full overflow-y-auto">
        <AnimatePresence mode="wait">
          {/* STAGE 1: SECURE DEVICE VERIFICATION */}
          {stage === 'verify' && (
            <motion.div
              key="stage-verify"
              initial={{ opacity: 0, y: 18, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -14, scale: 0.97 }}
              transition={{ duration: 0.35 }}
              className="rounded-3xl bg-[#FAF8F4]/92 backdrop-blur-xl p-7 text-center shadow-[0_24px_60px_-15px_rgba(28,33,32,0.28)]"
            >
              <div className="text-sm font-extrabold tracking-tight text-[#065F46] mb-4">Agentic Pay</div>
              <SecurityEmblem3D verified={emblemVerified} />
              <h1 className="mt-4 text-[clamp(1.25rem,3vw,1.5rem)] font-extrabold text-[#1C2120] tracking-tight">
                {emblemVerified ? 'Device Verified' : 'Verify Your Device'}
              </h1>
              <p className="mt-1.5 text-xs text-[#525B58] leading-relaxed">
                Confirm with your device biometric or screen lock to reveal the payment interface.
              </p>

              <button
                type="button"
                disabled={verifyingDevice || emblemVerified || !order}
                onClick={handleDeviceVerification}
                className="mt-6 w-full py-3.5 rounded-2xl text-xs font-bold uppercase tracking-wider bg-[#065F46] hover:bg-[#08785C] text-white shadow-lg shadow-[#065F46]/25 transition-all disabled:opacity-60 inline-flex items-center justify-center gap-2"
              >
                <Lock className="w-3.5 h-3.5" />
                {verifyingDevice ? 'Verifying…' : emblemVerified ? 'Verified' : 'Verify & Continue'}
              </button>
            </motion.div>
          )}

          {/* STAGE 2 & 3: FLOATING 3D PAYMENT INTERFACE */}
          {stage === 'pay' && order && (
            <motion.div
              key="stage-pay"
              initial={{ opacity: 0, y: 20, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              transition={{ duration: 0.4 }}
              className="rounded-3xl bg-[#FAF8F4]/94 backdrop-blur-xl p-6 text-center shadow-[0_28px_70px_-15px_rgba(28,33,32,0.32)] space-y-4"
            >
              <div className="text-sm font-extrabold tracking-tight text-[#065F46]">Agentic Pay</div>

              <div
                className="text-[clamp(1.75rem,5vw,2.25rem)] font-extrabold text-[#1C2120] tracking-tight"
                style={{ fontVariantNumeric: 'tabular-nums' }}
              >
                {formatINR(order.amount_minor)}
              </div>

              <div className="mx-auto w-fit p-3 rounded-2xl bg-white shadow-sm">
                {qrDataUrl ? (
                  <img
                    src={qrDataUrl}
                    alt="Agentic Pay UPI QR"
                    className="w-[clamp(160px,36vw,210px)] h-[clamp(160px,36vw,210px)] block"
                  />
                ) : (
                  <div className="w-44 h-44 flex items-center justify-center text-xs text-[#525B58]">
                    Generating QR…
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={handleCopyUpi}
                className="w-full py-3.5 px-4 rounded-2xl text-xs font-bold bg-[#065F46] hover:bg-[#08785C] text-white shadow-md shadow-[#065F46]/20 transition-all inline-flex items-center justify-center gap-2"
              >
                {copied ? (
                  <>
                    <Check className="w-4 h-4" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="w-4 h-4" />
                    <span>Copy UPI ID</span>
                  </>
                )}
              </button>
            </motion.div>
          )}

          {/* STAGE 4: CELEBRATION & RECEIPT */}
          {stage === 'celebrate' && order && (
            <motion.div
              key="stage-celebrate"
              initial={{ opacity: 0, scale: 0.92 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.45 }}
              className="rounded-3xl bg-[#FAF8F4]/95 backdrop-blur-xl p-7 text-center shadow-[0_28px_70px_-15px_rgba(6,95,70,0.35)] space-y-5"
            >
              <div className="text-sm font-extrabold tracking-tight text-[#065F46]">Agentic Pay</div>

              <div className="w-14 h-14 mx-auto rounded-full bg-[#065F46] text-white flex items-center justify-center shadow-lg shadow-[#065F46]/30">
                <Check className="w-7 h-7 stroke-[3]" />
              </div>

              <h2 className="text-xl font-extrabold text-[#1C2120] tracking-tight">Payment successful</h2>

              <div className="space-y-2.5 text-xs text-left pt-1" style={{ fontVariantNumeric: 'tabular-nums' }}>
                <div className="flex justify-between py-2 border-b border-[#E5E0D5]">
                  <span className="text-[#525B58]">Amount paid</span>
                  <span className="font-extrabold text-[#1C2120]">{formatINR(order.amount_minor)}</span>
                </div>
                <div className="flex justify-between py-2 border-b border-[#E5E0D5]">
                  <span className="text-[#525B58]">Reference</span>
                  <span className="font-mono font-semibold text-[#1C2120]">{order.id.slice(0, 18)}</span>
                </div>
                <div className="flex justify-between py-2">
                  <span className="text-[#525B58]">UTR</span>
                  <span className="font-mono font-semibold text-[#065F46]">
                    {order.utr || 'Unavailable'}
                  </span>
                </div>
              </div>
            </motion.div>
          )}

          {/* FAIL-CLOSED UNAVAILABLE / EXPIRED */}
          {(stage === 'unavailable' || stage === 'expired') && (
            <motion.div
              key="stage-unavailable"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              className="rounded-3xl bg-[#FAF8F4]/94 backdrop-blur-xl p-7 text-center shadow-xl space-y-3"
            >
              <div className="text-sm font-extrabold text-[#065F46]">Agentic Pay</div>
              <ShieldAlert className="w-9 h-9 text-[#B45309] mx-auto" />
              <h2 className="text-lg font-extrabold text-[#1C2120]">
                {stage === 'expired' ? 'Session Expired' : 'Verification Unavailable'}
              </h2>
              <p className="text-xs text-[#525B58]">
                {verifyError || 'This payment session cannot proceed on this device.'}
              </p>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  )
}
