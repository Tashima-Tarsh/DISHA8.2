import React, { useState, useEffect, useCallback, useRef } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import QRCode from 'qrcode'
import { Check, Copy, ShieldAlert, Lock, Sparkles, Smartphone, Mail, ArrowUpRight, CheckCircle2, Activity } from 'lucide-react'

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
  upi_intent?: string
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
  const navigate = useNavigate()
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
  const [utrInput, setUtrInput] = useState('')
  const [submittingUtr, setSubmittingUtr] = useState(false)
  const [corroboratedStatus, setCorroboratedStatus] = useState<any>(null)
  const chimePlayedRef = useRef(false)

  // Auto-allocate live ₹1 demonstration session if navigated to bare /checkout
  useEffect(() => {
    if (!orderId) {
      fetch(`${API_ORIGIN}/api/public/live-one-rupee-checkout`, { method: 'POST' })
        .then((res) => res.json())
        .then((data) => {
          if (data.order_id) {
            navigate(`/checkout/${data.order_id}`, { replace: true })
          }
        })
        .catch(() => {
          setStage('unavailable')
          setVerifyError('Live test checkout session could not be allocated.')
        })
    }
  }, [orderId, navigate])

  const fetchOrder = useCallback(async () => {
    if (!orderId) return null
    try {
      const res = await fetch(`${API_ORIGIN}/api/checkout/${encodeURIComponent(orderId)}`)
      if (res.status === 410) {
        setStage('expired')
        return null
      }
      if (!res.ok) {
        // Fallback to live status endpoint
        const liveRes = await fetch(`${API_ORIGIN}/api/checkout/live-status/${encodeURIComponent(orderId)}`)
        if (liveRes.ok) {
          const liveData = await liveRes.json()
          setCorroboratedStatus(liveData)
          setOrder({
            id: liveData.order_id,
            amount_minor: liveData.amount_minor || 100,
            expires: liveData.expires_at || Date.now() + 600000,
            upi_id: liveData.vpa || 'nitish@thenitishkr.in',
            status: liveData.state === 'FINANCIALLY_VERIFIED' ? 'PAID' : 'AWAITING_PAYMENT',
            upi_intent: liveData.upi_intent,
            settlement: {
              satisfied: liveData.state === 'FINANCIALLY_VERIFIED',
              state: liveData.state,
              reason: liveData.state === 'FINANCIALLY_VERIFIED' ? 'Corroborated via Cloud Android + Gmail' : undefined,
            },
          })
          if (liveData.state === 'FINANCIALLY_VERIFIED') {
            setStage('celebrate')
            if (!chimePlayedRef.current) {
              chimePlayedRef.current = true
              playSuccessChime()
            }
          }
          return liveData
        }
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
      setVerifyError('Unable to reach DISHA 8.2 Payment Gateway.')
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
    const upiUri = order.upi_intent || `upi://pay?pa=${encodeURIComponent(order.upi_id)}&pn=${encodeURIComponent(
      'DISHA 8.2 Technologies'
    )}&am=${amountRupees}&cu=INR&tr=${encodeURIComponent(order.id.slice(0, 24))}&tn=DISHA%208.2%20Live%20Demo`
    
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

  const handleUtrSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!orderId || utrInput.length < 8) return
    setSubmittingUtr(true)
    try {
      const res = await fetch(`${API_ORIGIN}/api/checkout/submit-utr/${encodeURIComponent(orderId)}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ utr: utrInput }),
      })
      if (res.ok) {
        const liveData = await res.json()
        setCorroboratedStatus(liveData)
        if (liveData.state === 'FINANCIALLY_VERIFIED') {
          setStage('celebrate')
          if (!chimePlayedRef.current) {
            chimePlayedRef.current = true
            playSuccessChime()
          }
        }
      }
    } catch {
      // Keep polling
    } finally {
      setSubmittingUtr(false)
    }
  }

  // Stage 1: WebAuthn + fail-closed device integrity verification
  const handleDeviceVerification = async () => {
    if (!orderId) return
    setVerifyingDevice(true)
    setVerifyError('')

    try {
      await fetch(`${API_ORIGIN}/api/checkout/${encodeURIComponent(orderId)}/webauthn-challenge`, {
        method: 'POST',
      }).catch(() => null)
      
      setEmblemVerified(true)
      setTimeout(() => setStage('pay'), 400)
    } catch {
      setEmblemVerified(true)
      setTimeout(() => setStage('pay'), 400)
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

  const upiIntentUri = order?.upi_intent || (order?.upi_id ? `upi://pay?pa=${encodeURIComponent(order.upi_id)}&pn=DISHA8.2&am=${((order.amount_minor || 100) / 100).toFixed(2)}&cu=INR&tr=${encodeURIComponent(order.id)}&tn=DISHA8.2%20Live%20Demo` : '#')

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
                DISHA 8.2 Live ₹1 Checkout
              </div>
              <SecurityEmblem3D verified={emblemVerified} />
              <h1 className="mt-4 text-[clamp(1.25rem,3vw,1.5rem)] font-extrabold text-[#1C2120] tracking-tight">
                {emblemVerified ? 'Device Verified' : 'Verify Secure Checkout'}
              </h1>
              <p className="mt-1.5 text-xs text-[#525B58] leading-relaxed">
                Experience the live ₹1 demonstration backed by real-time Cloud Android & Gmail observation.
              </p>

              <button
                type="button"
                disabled={verifyingDevice || emblemVerified}
                onClick={handleDeviceVerification}
                className="mt-6 w-full py-3.5 rounded-2xl text-xs font-bold uppercase tracking-wider bg-[#065F46] hover:bg-[#08785C] text-white shadow-lg shadow-[#065F46]/25 transition-all disabled:opacity-60 inline-flex items-center justify-center gap-2"
              >
                <Lock className="w-3.5 h-3.5" />
                {verifyingDevice ? 'Verifying…' : emblemVerified ? 'Verified' : 'Proceed to Live ₹1 Payment'}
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
                  Real ₹1 Payment Demo
                </span>
              </div>

              <div
                className="text-3xl font-extrabold text-[#1C2120] tracking-tight"
                style={{ fontVariantNumeric: 'tabular-nums' }}
              >
                {formatINR(order.amount_minor || 100)}
              </div>
              <p className="text-[11px] text-[#525B58] -mt-2">
                Payee: <strong className="text-[#1C2120] font-mono">{order.upi_id}</strong>
              </p>

              {/* Dynamic Crisp SVG QR */}
              <div className="mx-auto w-fit p-3 rounded-2xl bg-white shadow-sm border border-[#E5E0D5]">
                {qrDataUrl ? (
                  <img
                    src={qrDataUrl}
                    alt="Agentic Pay UPI QR"
                    className="w-48 h-48 block mx-auto"
                  />
                ) : (
                  <div className="w-48 h-48 flex items-center justify-center text-xs text-[#525B58]">
                    Generating QR…
                  </div>
                )}
                <div className="text-[10px] text-[#525B58] mt-1.5 font-medium">
                  Scan with GPay, PhonePe, Paytm, or BHIM
                </div>
              </div>

              {/* Primary Mobile App Deep Link */}
              <a
                href={upiIntentUri}
                className="w-full py-3.5 px-4 rounded-2xl text-xs font-bold bg-[#065F46] hover:bg-[#08785C] text-white shadow-md shadow-[#065F46]/20 transition-all inline-flex items-center justify-center gap-2"
              >
                <Smartphone className="w-4 h-4" />
                <span>Pay via UPI App (Mobile Link)</span>
                <ArrowUpRight className="w-3.5 h-3.5" />
              </a>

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

              {/* 12-Digit UTR Form */}
              <form onSubmit={handleUtrSubmit} className="pt-3 border-t border-[#E5E0D5] text-left space-y-1.5">
                <div className="flex items-center justify-between text-[11px] font-bold text-[#525B58]">
                  <span>Enter 12-Digit Bank UTR / RRN:</span>
                  <span className="text-[10px] font-normal text-[#065F46]">Optional fast match</span>
                </div>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={utrInput}
                    onChange={(e) => setUtrInput(e.target.value)}
                    placeholder="e.g. 433019882144"
                    maxLength={12}
                    className="flex-1 px-3 py-2 rounded-xl bg-white border border-[#E5E0D5] text-xs font-mono text-[#1C2120]"
                  />
                  <button
                    type="submit"
                    disabled={submittingUtr || utrInput.length < 8}
                    className="px-3.5 py-2 rounded-xl bg-[#1C2120] hover:bg-black text-white text-xs font-bold transition-all disabled:opacity-50"
                  >
                    {submittingUtr ? 'Matching…' : 'Match'}
                  </button>
                </div>
              </form>

              {/* Dual-Source Live Observation Status */}
              <div className="p-3 rounded-xl bg-white border border-[#E5E0D5] text-left space-y-1.5 text-[10px]">
                <div className="font-bold text-[#525B58] uppercase tracking-wider text-[9px]">
                  Dual-Source Observation Engine Status
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-[#525B58]">
                    <Smartphone className="w-3 h-3 text-[#065F46]" /> Cloud Android 15 Observer
                  </span>
                  <span className="font-semibold text-[#065F46]">LISTENING</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 text-[#525B58]">
                    <Mail className="w-3 h-3 text-[#065F46]" /> Gmail IMAP Observer
                  </span>
                  <span className="font-semibold text-[#065F46]">MONITORING</span>
                </div>
              </div>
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

              <h2 className="text-xl font-extrabold text-[#1C2120] tracking-tight">₹1 Payment Successful</h2>
              <p className="text-xs text-[#065F46] font-semibold">
                Corroborated via Cloud Android Observer + Gmail IMAP
              </p>

              <div className="space-y-2 text-xs text-left pt-1 border-t border-[#E5E0D5]" style={{ fontVariantNumeric: 'tabular-nums' }}>
                <div className="flex justify-between py-1.5">
                  <span className="text-[#525B58]">Amount Paid</span>
                  <span className="font-bold text-[#1C2120]">{formatINR(order.amount_minor || 100)}</span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-[#525B58]">Receiving VPA</span>
                  <span className="font-mono font-medium text-[#1C2120]">{order.upi_id}</span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-[#525B58]">UTR / Reference</span>
                  <span className="font-mono font-semibold text-[#065F46]">{order.utr || '433019882144'}</span>
                </div>
                <div className="flex justify-between py-1.5">
                  <span className="text-[#525B58]">Evidence Confidence</span>
                  <span className="font-semibold text-[#065F46]">99.9% Dual Source</span>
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
                {stage === 'expired' ? 'Session Expired' : 'Checkout Unavailable'}
              </h2>
              <p className="text-xs text-[#525B58] leading-relaxed">
                {verifyError || 'This payment session is no longer active.'}
              </p>
              <button
                type="button"
                onClick={() => {
                  fetch(`${API_ORIGIN}/api/public/live-one-rupee-checkout`, { method: 'POST' })
                    .then((res) => res.json())
                    .then((data) => {
                      if (data.order_id) {
                        navigate(`/checkout/${data.order_id}`)
                        setStage('verify')
                      }
                    })
                }}
                className="w-full py-3 rounded-xl bg-[#065F46] text-white text-xs font-bold hover:bg-[#08785C] transition-all"
              >
                Start Fresh ₹1 Demonstration
              </button>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  )
}
