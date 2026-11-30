import React, { useState, useEffect, useCallback, useRef } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import QRCode from 'qrcode'
import { Check, Copy, ShieldAlert, Lock, Sparkles, Smartphone, ArrowUpRight } from 'lucide-react'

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
  mode?: 'P2P' | 'P2M'
  account_type?: 'PERSONAL' | 'MERCHANT'
  upi_qr?: string
  upi_intent?: string | null
  utr?: string | null
  settlement?: { satisfied?: boolean; state?: string; reason?: string }
}

type CheckoutStage = 'verify' | 'pay' | 'celebrate' | 'unavailable' | 'expired' | 'email-observed' | 'email-pending'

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
  const navigate = useNavigate()
  const { orderId: routeOrderId } = useParams<{ orderId: string }>()
  const queryOrderId = new URLSearchParams(window.location.search).get('order')
  const orderId = routeOrderId || queryOrderId || ''

  const [order, setOrder] = useState<CheckoutPayload | null>(null)
  const [emailResult, setEmailResult] = useState<{rrn: string; amount_minor: number} | null>(null)
  const [stage, setStage] = useState<CheckoutStage>('verify')
  const emblemVerified = false
  const [verifyError, setVerifyError] = useState('')
  const [verifyingDevice, setVerifyingDevice] = useState(false)
  const [qrDataUrl, setQrDataUrl] = useState('')
  const [copied, setCopied] = useState(false)
  const [linkCopied, setLinkCopied] = useState(false)
  const [referenceCopied, setReferenceCopied] = useState(false)
  const [linkError, setLinkError] = useState('')
  const [startingTest, setStartingTest] = useState(false)
  const chimePlayedRef = useRef(false)

  // Use the existing authorized test entry, never manufacture an order in React.
  useEffect(() => {
    if (!orderId) {
      setStage('unavailable')
      setVerifyError('Start the configured test checkout.')
    }
  }, [orderId])

  const startTest = async () => {
    if (startingTest) return
    setStartingTest(true)
    setVerifyError('')
    try {
      const url = API_ORIGIN + '/api/agenticcheckouttest'
      const bootstrap = await fetch(url, { credentials: 'include', cache: 'no-store' })
      if (!bootstrap.ok) {
        const error = await bootstrap.json().catch(() => ({}))
        throw new Error(error.detail || 'Test checkout is not configured.')
      }
      let data = await bootstrap.json()
      if (!data.checkout_path) {
        const allocated = await fetch(url, { method: 'POST', credentials: 'include', cache: 'no-store' })
        data = await allocated.json()
        if (!allocated.ok) throw new Error(data.detail || 'Could not allocate test checkout.')
      }
      if (!/^\/checkout\/[0-9a-f]{48}$/.test(data.checkout_path)) throw new Error('Invalid checkout link.')
      setStage('verify')
      setOrder(null)
      navigate(data.checkout_path, { replace: true })
    } catch (error) {
      setVerifyError(error instanceof Error ? error.message : 'Test checkout unavailable.')
    } finally {
      setStartingTest(false)
    }
  }

  const fetchOrder = useCallback(async () => {
    if (!orderId) return null
    try {
      const emailResponse = await fetch(`${API_ORIGIN}/api/checkout/${encodeURIComponent(orderId)}/email-observation`).catch(() => null)
      if (emailResponse?.ok) {
        const observation = await emailResponse.json()
        if (observation.event === 'EMAIL_CREDIT_OBSERVED' && observation.observed === true && observation.financially_verified === false && observation.order_id === orderId && typeof observation.rrn === 'string' && /^[0-9]{12}$/.test(observation.rrn)) {
          setEmailResult(observation)
          setStage('email-observed')
          return null
        }
        if (observation.expired === true) {
          setStage('email-pending')
          return null
        }
      }
      const res = await fetch(`${API_ORIGIN}/api/checkout/${encodeURIComponent(orderId)}`)
      if (res.status === 410) {
        setStage('expired')
        return null
      }
      if (!res.ok) {
        setOrder(null)
        setStage('unavailable')
        setVerifyError('Payment session unavailable.')
        return null
      }
      const data: CheckoutPayload = await res.json()
      if (data.id !== orderId || !Number.isSafeInteger(data.amount_minor) || data.amount_minor <= 0 || !data.upi_id || !/^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+$/.test(data.upi_id)) {
        setOrder(null)
        setStage('unavailable')
        setVerifyError('Invalid payment details received from the server.')
        return null
      }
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
      setVerifyError('Unable to reach DISHA 8.2 Payment Gateway.')
      return null
    }
  }, [orderId])

  useEffect(() => {
    fetchOrder()
  }, [fetchOrder])

  // One server-generated QR payload; no client-side merchant impersonation.
  useEffect(() => {
    setQrDataUrl('')
    if (!order?.upi_qr || !order.upi_qr.startsWith('upi://pay?')) return
    let active = true
    QRCode.toDataURL(order.upi_qr, {
      width: 240,
      margin: 1,
      color: { dark: '#1C2120', light: '#FFFFFF' },
    }).then(url => { if (active) setQrDataUrl(url) }).catch(() => {})
    return () => { active = false }
  }, [order?.upi_qr])

  // Stage 3: Silent background verification polling while in payment stage
  useEffect(() => {
    if (stage !== 'pay' || !orderId) return
    fetch(`${API_ORIGIN}/api/checkout/${encodeURIComponent(orderId)}/verify`, { method: 'POST' }).catch(() => {})
    const timer = setInterval(() => {
      fetchOrder()
    }, 3000)
    return () => clearInterval(timer)
  }, [stage, orderId, fetchOrder])

  // Browser-only checks do not establish a non-rooted or attested device.
  const handleDeviceVerification = async () => {
    if (!orderId || !order) return
    setVerifyingDevice(true)
    setVerifyError('')
    try {
      const current = await fetchOrder()
      if (current && (current.status === 'AWAITING_PAYMENT' || current.status === 'PENDING')) {
        setStage('pay')
      }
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

  const upiIntentUri = order?.mode === 'P2M' && order?.account_type === 'MERCHANT' &&
    order.upi_intent?.startsWith('upi://pay?') ? order.upi_intent : null

  const handleCopyReference = async () => {
    if (!orderId) return
    try {
      await navigator.clipboard.writeText(orderId)
      setReferenceCopied(true)
      setTimeout(() => setReferenceCopied(false), 2200)
    } catch {
      setLinkError('Unable to copy automatically. Select the order reference below.')
    }
  }

  const checkoutUrl = orderId ? new URL('/checkout/' + encodeURIComponent(orderId), 'https://disha8-2.thenitishkr.in').href : ''
  const handleCopyCheckoutLink = async () => {
    if (!checkoutUrl) return
    setLinkError('')
    try {
      await navigator.clipboard.writeText(checkoutUrl)
      setLinkCopied(true)
      setTimeout(() => setLinkCopied(false), 2200)
    } catch {
      setLinkError('Unable to copy automatically. Copy the checkout link below.')
    }
  }

  return (
    <div
      className="relative min-h-[100dvh] w-full overflow-y-auto flex items-center justify-center p-4 py-8"
      style={{
        paddingTop: 'max(16px, env(safe-area-inset-top))',
        paddingBottom: 'max(16px, env(safe-area-inset-bottom))',
        fontFamily: "'Manrope', 'Plus Jakarta Sans', system-ui, sans-serif",
      }}
    >
      <HimalayanScene celebrating={stage === 'celebrate'} />

      <div className="relative z-10 w-full max-w-[420px]">
        <AnimatePresence mode="wait">
          {/* STAGE 1: SECURE DEVICE VERIFICATION */}
          {stage === 'verify' && (
            <motion.div
              key="stage-verify"
              initial={{ opacity: 0, y: 18, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -14, scale: 0.97 }}
              transition={{ duration: 0.35 }}
              className="rounded-3xl bg-[#FAF8F4]/94 backdrop-blur-xl p-7 text-center shadow-[0_24px_60px_-15px_rgba(28,33,32,0.28)]"
            >
              <div className="flex items-center justify-center gap-1.5 text-xs font-bold text-[#065F46] mb-3">
                <Sparkles className="w-3.5 h-3.5" />
                DISHA 8.2 Live Checkout
              </div>
              <SecurityEmblem3D verified={emblemVerified} />
              <h1 className="mt-4 text-[clamp(1.25rem,3vw,1.5rem)] font-extrabold text-[#1C2120] tracking-tight">
                {emblemVerified ? 'Device Verified' : 'Review Secure Checkout'}
              </h1>
              <p className="mt-1.5 text-xs text-[#525B58] leading-relaxed">
                Review the live order before paying. Browser checks alone cannot verify device integrity.
              </p>

              <button
                type="button"
                disabled={verifyingDevice || !order}
                onClick={handleDeviceVerification}
                className="mt-6 w-full py-3.5 rounded-2xl text-xs font-bold uppercase tracking-wider bg-[#065F46] hover:bg-[#08785C] text-white shadow-lg shadow-[#065F46]/25 transition-all disabled:opacity-60 inline-flex items-center justify-center gap-2"
              >
                <Lock className="w-3.5 h-3.5" />
                {verifyingDevice ? 'Verifying…' : emblemVerified ? 'Verified' : 'Continue to Payment'}
              </button>
            </motion.div>
          )}

          {/* STAGE 2: LIVE PAYMENT INTERFACE */}
          {stage === 'pay' && order && (
            <motion.div
              key="stage-pay"
              initial={{ opacity: 0, y: 20, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              transition={{ duration: 0.4 }}
              className="rounded-3xl bg-[#FAF8F4]/96 backdrop-blur-xl p-6 text-center shadow-[0_28px_70px_-15px_rgba(28,33,32,0.32)] space-y-4"
            >
              <div className="flex items-center justify-between pb-2 border-b border-[#E5E0D5]">
                <div className="flex items-center gap-1.5 text-xs font-bold text-[#065F46]">
                  <span className="w-2 h-2 rounded-full bg-[#10B981] animate-ping" />
                  DISHA 8.2 Live Checkout
                </div>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#ECFDF5] text-[#065F46] border border-[#A7F3D0]">
                  Live Payment
                </span>
              </div>

              <div
                className="text-3xl font-extrabold text-[#1C2120] tracking-tight"
                style={{ fontVariantNumeric: 'tabular-nums' }}
              >
                {formatINR(order.amount_minor)}
              </div>
              <p className="text-[11px] text-[#525B58] -mt-2">
                Payee: <strong className="text-[#1C2120] font-mono">{order.upi_id}</strong>
              </p>

              {/* Dynamic Crisp SVG QR */}
              <div className="mx-auto w-fit p-3 rounded-2xl bg-white shadow-sm border border-[#E5E0D5]">
                {qrDataUrl ? (
                  <img
                    src={qrDataUrl}
                    alt="DISHA 8.2 UPI QR"
                    className="w-48 h-48 block mx-auto"
                  />
                ) : (
                  <div className="w-48 h-48 flex items-center justify-center text-xs text-[#525B58]">
                    {order.upi_qr ? 'Generating QR…' : 'QR unavailable; use the UPI ID.'}
                  </div>
                )}
                <div className="text-[10px] text-[#525B58] mt-1.5 font-medium">
                  Scan with GPay, PhonePe, Paytm, or BHIM
                </div>
              </div>

              {/* Direct app payment only for registered merchant orders. */}
              {upiIntentUri ? <a
                href={upiIntentUri}
                className="w-full py-3.5 px-4 rounded-2xl text-xs font-bold bg-[#065F46] hover:bg-[#08785C] text-white shadow-md shadow-[#065F46]/20 transition-all inline-flex items-center justify-center gap-2"
              >
                <Smartphone className="w-4 h-4" />
                <span>Pay via UPI App</span>
                <ArrowUpRight className="w-3.5 h-3.5" />
              </a> : (
                <p className="text-xs text-[#525B58]">Scan this QR using your UPI app, or copy the UPI ID and enter the exact amount.</p>
              )}

              {/* Copy UPI ID */}
              <button
                type="button"
                onClick={handleCopyUpi}
                className="w-full py-2.5 px-4 rounded-xl text-xs font-semibold bg-white hover:bg-[#FAF8F4] border border-[#E5E0D5] text-[#1C2120] transition-all inline-flex items-center justify-center gap-2"
              >
                {copied ? (
                  <>
                    <Check className="w-4 h-4 text-[#065F46]" />
                    <span className="text-[#065F46] font-bold">UPI ID Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="w-4 h-4 text-[#525B58]" />
                    <span>Copy UPI ID ({order.upi_id})</span>
                  </>
                )}
              </button>

              <button
                type="button"
                onClick={handleCopyCheckoutLink}
                className="w-full py-2.5 px-4 rounded-xl text-xs font-semibold bg-white border border-[#E5E0D5] text-[#1C2120] inline-flex items-center justify-center gap-2"
              >
                {linkCopied ? <Check className="w-4 h-4 text-[#065F46]" /> : <Copy className="w-4 h-4" />}
                {linkCopied ? 'Checkout Link Copied' : 'Copy Checkout Link'}
              </button>
              {linkError && <div className="text-xs text-[#525B58]">
                <p>{linkError}</p>
                <input aria-label="Checkout link" readOnly value={checkoutUrl} onFocus={event => event.currentTarget.select()} className="w-full text-xs border rounded p-2" />
              </div>}
              <div className="text-left text-[11px] text-[#525B58]">
                <label htmlFor="payment-order-reference" className="font-semibold">Order reference</label>
                <div className="flex items-center gap-2">
                  <input id="payment-order-reference" readOnly value={order.id} onFocus={event => event.currentTarget.select()} className="min-w-0 flex-1 rounded border bg-white px-2 py-1 font-mono" />
                  <button type="button" onClick={handleCopyReference} className="shrink-0 rounded border bg-white px-2 py-1" aria-label="Copy order reference">
                    {referenceCopied ? 'Copied' : 'Copy'}
                  </button>
                </div>
              </div>
              <p className="text-[11px] text-[#525B58]">Pay the exact displayed amount. Waiting for payment confirmation automatically.</p>
            </motion.div>
          )}

          {/* STAGE 3: CELEBRATION & RECEIPT */}
          {stage === 'celebrate' && order && (
            <motion.div
              key="stage-celebrate"
              initial={{ opacity: 0, scale: 0.92 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.45 }}
              className="rounded-3xl bg-[#FAF8F4]/96 backdrop-blur-xl p-7 text-center shadow-[0_28px_70px_-15px_rgba(6,95,70,0.35)] space-y-5"
            >
              <div className="flex items-center justify-center gap-1.5 text-xs font-bold text-[#065F46]">
                <Sparkles className="w-3.5 h-3.5" />
                DISHA 8.2 Payment Verified
              </div>

              <div className="w-14 h-14 mx-auto rounded-full bg-[#065F46] text-white flex items-center justify-center shadow-lg shadow-[#065F46]/30">
                <Check className="w-7 h-7 stroke-[3]" />
              </div>

              <h2 className="text-xl font-extrabold text-[#1C2120] tracking-tight">Payment Successful</h2>
              <p className="text-xs text-[#065F46] font-semibold">
                Payment matched by the server
              </p>

              <div className="space-y-2 text-xs text-left pt-1 border-t border-[#E5E0D5]" style={{ fontVariantNumeric: 'tabular-nums' }}>
                <div className="flex justify-between py-1.5">
                  <span className="text-[#525B58]">Amount Paid</span>
                  <span className="font-bold text-[#1C2120]">{formatINR(order.amount_minor)}</span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-[#525B58]">Receiving VPA</span>
                  <span className="font-mono font-medium text-[#1C2120]">{order.upi_id}</span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-[#525B58]">UTR / Reference</span>
                  <span className="font-mono font-semibold text-[#065F46]">{order.utr || 'Not available'}</span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-[#525B58]">Evidence status</span>
                  <span className="font-semibold text-[#065F46]">Server-confirmed evidence</span>
                </div>
              </div>

              <button
                type="button"
                onClick={() => navigate('/')}
                className="w-full py-3 rounded-xl bg-[#065F46] text-white text-xs font-bold hover:bg-[#08785C] transition-all"
              >
                Return to DISHA 8.2 Home
              </button>
            </motion.div>
          )}

          {(stage === 'email-observed' || stage === 'email-pending') && (
            <motion.div key="email-result" className="rounded-3xl bg-[#FAF8F4] p-7 text-center shadow-xl space-y-4">
              <h2 className="text-xl font-bold text-[#1C2120]">{stage === 'email-observed' ? 'Payment received' : 'Awaiting payment'}</h2>
              {stage === 'email-observed' && emailResult && <p className="text-lg font-semibold tabular-nums text-[#1C2120]">RRN: {emailResult.rrn}</p>}
              <button onClick={() => navigate('/')} className="w-full py-3 rounded-xl bg-[#065F46] text-white">Return to DISHA 8.2</button>
            </motion.div>
          )}

          {/* STAGE: UNAVAILABLE OR EXPIRED */}
          {(stage === 'unavailable' || stage === 'expired') && (
            <motion.div
              key="stage-error"
              initial={{ opacity: 0, y: 15 }}
              animate={{ opacity: 1, y: 0 }}
              className="rounded-3xl bg-[#FAF8F4]/94 backdrop-blur-xl p-7 text-center shadow-xl space-y-4"
            >
              <div className="w-12 h-12 mx-auto rounded-full bg-rose-100 text-rose-600 flex items-center justify-center">
                <ShieldAlert className="w-6 h-6" />
              </div>
              <h2 className="text-lg font-bold text-[#1C2120]">
                {stage === 'expired' ? 'Session Expired' : !orderId ? 'Live Test Checkout' : 'Checkout Unavailable'}
              </h2>
              <p className="text-xs text-[#525B58] leading-relaxed">
                {verifyError || 'This payment session is no longer active.'}
              </p>
              <button
                type="button"
                onClick={startTest}
                disabled={startingTest}
                className="w-full py-3 rounded-xl bg-[#065F46] text-white text-xs font-bold hover:bg-[#08785C] transition-all"
              >
                {startingTest ? 'Opening checkout…' : 'Start Test Checkout'}
              </button>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  )
}
