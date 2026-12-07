import QRCode from 'qrcode'
import React, { useState, useEffect, useCallback, useRef } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { Check, Copy, X, Lock, Sparkles, RefreshCw } from 'lucide-react'

import { API_ORIGIN } from '../lib/api'
import { startReceiptObservation } from '../lib/receiptVision'
import { formatINR } from '../lib/format'
import { GooglePayResponseLab } from '../components/checkout/GooglePayResponseLab'
import { HimalayanScene } from '../components/checkout/HimalayanScene'
import { SecurityEmblem3D } from '../components/checkout/SecurityEmblem3D'

interface DaaceInstance {
  id: string
  public_identity: string
  merchant_id: string
  account_id: string
  amount_paise: number
  currency: string
  state: string
  receiving_vpa: string
  fencing_token: number
  created_at: number
  updated_at: number
  closed_at: number | null
  first_copy_at: number | null
  observation_window_ends_at: number | null
  bank_credit_timestamp: number | null
  bank_rrn: string | null
  amount_matched: boolean
  rrn_consumed: boolean
  certificate_id: string | null
  terminal: boolean
  financially_verified: boolean
  payment_status: string
}

const OBSERVATION_WINDOW_SECONDS = 60

type DaaceStage = 'verify' | 'pay' | 'observing' | 'certified' | 'closed' | 'rto_failed' | 'unavailable' | 'expired'

function formatCountdown(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  const m = Math.floor(s / 60)
  const r = s % 60
  return `${m}:${String(r).padStart(2, '0')}`
}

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
  const { orderId: routeDaaceId } = useParams<{ orderId: string }>()
  const queryDaaceId = new URLSearchParams(window.location.search).get('daace')
  const googlePayLab = new URLSearchParams(window.location.search).get('gpay_lab') === '1'
  const daaceId = routeDaaceId || queryDaaceId || ''

  const [daace, setDaace] = useState<DaaceInstance | null>(null)
  const [stage, setStage] = useState<DaaceStage>('verify')
  const [copied, setCopied] = useState(false)
  const [qr, setQr] = useState('')
  const [clock, setClock] = useState(Date.now())
  useEffect(() => { const timer = setInterval(() => setClock(Date.now()), 1000); return () => clearInterval(timer) }, [])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [startingTest, setStartingTest] = useState(false)
  const [amountInput, setAmountInput] = useState('')
  const [amountError, setAmountError] = useState('')
  const chimePlayedRef = useRef(false)
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const copiedForJourney = useRef('')
  const refreshInFlight = useRef(false)
  const stopVisionRef = useRef<(() => void) | null>(null)
  const visionAttemptId = useRef('')
  const [visionStatus, setVisionStatus] = useState('')

  const clearPoll = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

  const validateAmount = useCallback((raw: string): { ok: boolean; amountPaise?: number; error?: string } => {
    const trimmed = raw.replace(/,/g, '').trim()
    if (!trimmed) return { ok: false, error: 'Enter an amount' }
    const num = Number(trimmed)
    if (!Number.isFinite(num) || num <= 0) return { ok: false, error: 'Amount must be greater than zero' }
    if (num > 70000) return { ok: false, error: 'Amount exceeds ₹70,000 daily limit' }
    const paise = Math.round(num * 100)
    return { ok: true, amountPaise: paise }
  }, [])

  const handleAmountSelect = useCallback((amount: number) => {
    setAmountInput(amount.toString())
    setAmountError('')
  }, [])

  const startTest = useCallback(async () => {
    if (startingTest) return
    const validation = validateAmount(amountInput)
    if (!validation.ok) {
      setAmountError(validation.error!)
      return
    }
    setAmountError('')
    setStartingTest(true)
    setError('')
    try {
      const url = API_ORIGIN + '/api/agenticcheckouttest?amount_minor=' + validation.amountPaise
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
      if (!/^\/checkout\/daace_[0-9a-f]{40}$/.test(data.checkout_path)) throw new Error('Invalid checkout link.')
      setStage('verify')
      setDaace(null)
      navigate(data.checkout_path + (googlePayLab ? '?gpay_lab=1' : ''), { replace: true })
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Test checkout unavailable.')
    } finally {
      setStartingTest(false)
    }
  }, [amountInput, startingTest])

  const fetchDaace = useCallback(async (initial = false) => {
    if (!daaceId) {
      setStage('verify')
      setDaace(null)
      setError('')
      setLoading(false)
      return
    }
    if (refreshInFlight.current) return
    refreshInFlight.current = true
    try {
      if (initial) setLoading(true)
      const res = await fetch(`${API_ORIGIN}/api/daace/${encodeURIComponent(daaceId)}`)
      if (res.status === 404) {
        setStage('unavailable')
        setError('Payment session not found.')
        setLoading(false)
        return
      }
      if (!res.ok) {
        setStage('unavailable')
        setError('Payment session unavailable.')
        setLoading(false)
        return
      }
      let data: DaaceInstance = await res.json()
      if (!data.terminal && !data.observation_window_ends_at) {
        const started = await fetch(`${API_ORIGIN}/api/daace/${encodeURIComponent(daaceId)}/signal`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ event: 'checkout_opened' }) })
        if (!started.ok) throw new Error('Observation could not start')
        const refreshed = await fetch(`${API_ORIGIN}/api/daace/${encodeURIComponent(daaceId)}`, { cache: 'no-store' })
        if (!refreshed.ok) throw new Error('Observation unavailable')
        data = await refreshed.json()
        if (!data.observation_window_ends_at && !data.terminal) throw new Error('Observation not active')
      }
      setDaace(data)

      if (data.financially_verified && data.payment_status === "PAID") {
        setStage('certified')
        if (!chimePlayedRef.current) {
          chimePlayedRef.current = true
          playSuccessChime()
        }
        clearPoll()
      } else if (data.state === 'TIMEOUT') {
        setStage('rto_failed')
        clearPoll()
      } else if (data.terminal || data.state === 'CLOSED' || data.state === 'RECONCILIATION_REQUIRED') {
        setStage('closed')
        clearPoll()
      } else if (data.state === 'OBSERVING' || data.state === 'COPIED' || data.first_copy_at) {
        setStage('observing')
      } else {
        setStage('pay')
      }
    } catch {
      setStage('unavailable')
      setError('Unable to reach DISHA 8.2.')
    } finally {
      refreshInFlight.current = false
      setLoading(false)
    }
  }, [daaceId, clearPoll])

  useEffect(() => {
    fetchDaace(true)
  }, [fetchDaace])

  useEffect(() => {
    if (!daaceId || stage === 'certified' || stage === 'closed' || stage === 'rto_failed' || stage === 'unavailable' || stage === 'expired' || loading) return
    clearPoll()
    pollRef.current = setInterval(fetchDaace, 3000)
    return () => clearPoll()
  }, [daaceId, stage, fetchDaace, loading, clearPoll])

  // Migrate the legacy browser-return tracker to the canonical DAACE journey.
  // Visibility signals are observations, never evidence of money movement.
  useEffect(() => {
    if (!daaceId || !daace || daace.terminal || !['pay', 'observing'].includes(stage)) return
    let hidden = false
    const signal = (event: 'browser_hidden' | 'browser_visible') => {
      void fetch(`${API_ORIGIN}/api/daace/${encodeURIComponent(daaceId)}/signal`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event, client_ts: Math.floor(Date.now() / 1000) }),
        keepalive: true,
      }).catch(() => {})
    }
    const onVisibility = () => {
      if (copiedForJourney.current !== daaceId) return
      if (document.visibilityState === 'hidden') {
        if (!hidden) { hidden = true; signal('browser_hidden') }
      } else if (hidden) {
        hidden = false
        signal('browser_visible')
        void fetchDaace()
      }
    }
    const onFocus = () => {
      if (document.visibilityState === 'visible' && copiedForJourney.current === daaceId) {
        if (hidden) onVisibility()
        else void fetchDaace()
      }
    }
    document.addEventListener('visibilitychange', onVisibility)
    window.addEventListener('focus', onFocus)
    window.addEventListener('pageshow', onFocus)
    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
      window.removeEventListener('focus', onFocus)
      window.removeEventListener('pageshow', onFocus)
    }
  }, [daaceId, daace?.terminal, stage, fetchDaace])

  useEffect(() => {
    setVisionStatus('')
    visionAttemptId.current = ''
    return () => { stopVisionRef.current?.(); stopVisionRef.current = null }
  }, [daaceId])

  useEffect(() => {
    if (!['pay', 'observing'].includes(stage) || daace?.terminal) {
      stopVisionRef.current?.()
      stopVisionRef.current = null
    }
  }, [stage, daace?.terminal])

  const handleCopyUpi = async () => {
    if (!daace?.receiving_vpa || !daaceId) return
    try {
      const copy = navigator.clipboard.writeText(daace.receiving_vpa)
      if (daace.observation_window_ends_at && visionAttemptId.current !== daaceId) {
        visionAttemptId.current = daaceId
        stopVisionRef.current = startReceiptObservation({
          daaceId,
          deadline: daace.observation_window_ends_at,
          copied: copy,
          onStatus: setVisionStatus,
          onObserved: () => { void fetchDaace() },
        })
      }
      await copy
      copiedForJourney.current = daaceId
      setCopied(true)
      await fetch(`${API_ORIGIN}/api/daace/${encodeURIComponent(daaceId)}/signal`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event: 'copy_successful' }),
      }).catch(() => {})
      setTimeout(() => setCopied(false), 2200)
    } catch {
      await fetch(`${API_ORIGIN}/api/daace/${encodeURIComponent(daaceId)}/signal`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event: 'copy_failed' }),
      }).catch(() => {})
    }
  }

  useEffect(() => {
    let active = true
    setQr('')
    if (daace?.receiving_vpa && daace.observation_window_ends_at) {
      const uri = 'upi://pay?' + new URLSearchParams({ pa: daace.receiving_vpa, am: (daace.amount_paise / 100).toFixed(2), cu: 'INR', tn: daace.public_identity }).toString()
      QRCode.toDataURL(uri, { width: 220, margin: 2 }).then(value => { if (active) setQr(value) }).catch(() => {})
    }
    return () => { active = false }
  }, [daace?.receiving_vpa, daace?.amount_paise, daace?.public_identity, daace?.observation_window_ends_at])

  const remainingSeconds = (() => {
    if (!daace?.observation_window_ends_at) return null
    return daace.observation_window_ends_at - Math.floor(clock / 1000)
  })()

  return (
    <div
      className="relative min-h-[100dvh] w-full overflow-y-auto flex items-center justify-center p-4 py-8"
      style={{
        paddingTop: 'max(16px, env(safe-area-inset-top))',
        paddingBottom: 'max(16px, env(safe-area-inset-bottom))',
        fontFamily: "'Manrope', 'Plus Jakarta Sans', system-ui, sans-serif",
      }}
    >
      <HimalayanScene celebrating={stage === 'certified'} />

      <div className="relative z-10 w-full max-w-[420px]">
        {googlePayLab && daace && <GooglePayResponseLab key={daace.id} session={daace} active={stage === 'observing' && remainingSeconds !== null && remainingSeconds > 0} />}
        <AnimatePresence mode="wait">
          {/* LOADING */}
          {loading && (
            <motion.div
              key="stage-loading"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="rounded-3xl bg-[#FAF8F4]/92 backdrop-blur-xl p-7 text-center shadow-xl"
            >
              <div className="text-sm font-extrabold tracking-tight text-[#065F46]">DISHA 8.2</div>
              <div className="mt-4 flex h-6 w-6 items-center justify-center rounded-full border-4 border-[#065F46]/30 border-t-[#065F46] animate-[spin_1s_linear_infinite]" />
              <p className="mt-3 text-xs text-[#525B58]">Preparing your collection session…</p>
            </motion.div>
          )}

          {/* STAGE 1: SECURE CHECKOUT - MANUAL AMOUNT INPUT */}
          {!loading && stage === 'verify' && (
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
              <SecurityEmblem3D verified />
              <h1 className="mt-4 text-[clamp(1.25rem,3vw,1.5rem)] font-extrabold text-[#1C2120] tracking-tight">
                Enter Amount
              </h1>
              <p className="mt-1.5 text-xs text-[#525B58] leading-relaxed">
                Enter the amount you wish to pay via UPI.
              </p>

              {!daaceId ? (
                <div className="space-y-3 mt-6">
                  <div className="flex flex-col items-center gap-2">
                    <input
                      type="text"
                      value={amountInput}
                      onChange={(e) => setAmountInput(e.target.value.replace(/[^0-9.]/g, ''))}
                      placeholder="Amount in ₹"
                      className="w-full max-w-xs px-4 py-3 rounded-xl text-center text-lg font-bold text-[#1C2120] bg-white border border-[#A7F3D0] focus:ring-2 focus:ring-[#065F46] outline-none"
                    />
                    {amountError && <p className="text-xs text-[#B45309]">{amountError}</p>}
                    {error && <p role="alert" className="text-xs text-[#B45309]">{error}</p>}
                    <p className="text-[10px] text-[#525B58] uppercase tracking-wider">
                      Minimum ₹1 · Maximum ₹70,000
                    </p>
                  </div>
                  <div className="grid grid-cols-2 gap-2 mt-3 w-full max-w-xs">
                    {[500, 1000, 1500, 2000].map((amt) => (
                      <button
                        key={amt}
                        type="button"
                        disabled={startingTest}
                        onClick={() => handleAmountSelect(amt)}
                        className="py-2 rounded-xl border border-[#A7F3D0] bg-white text-[#065F46] text-xs font-bold hover:bg-[#ECFDF5] disabled:opacity-60 transition-all"
                      >
                        ₹{amt}
                      </button>
                    ))}
                  </div>
                  <button
                    type="button"
                    disabled={startingTest || !!amountError || !amountInput.trim()}
                    onClick={startTest}
                    className="w-full py-3.5 rounded-2xl text-xs font-bold uppercase tracking-wider bg-[#065F46] hover:bg-[#08785C] text-white shadow-lg shadow-[#065F46]/25 transition-all disabled:opacity-60 inline-flex items-center justify-center gap-2"
                  >
                    {startingTest ? (
                      <>
                        <div className="w-4 h-4 border-2 border-white/60 border-t-transparent rounded-full animate-spin" />
                        <span>Opening checkout…</span>
                      </>
                    ) : (
                      <>
                        <Lock className="w-4 h-4" />
                        <span>Pay Now</span>
                      </>
                    )}
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  disabled={!daace}
                  onClick={() => {
                    if (daace && (daace.state === 'CREATED' || daace.state === 'RESERVED')) {
                      setStage('pay')
                    }
                  }}
                  className="mt-6 w-full py-3.5 rounded-2xl text-xs font-bold uppercase tracking-wider bg-[#065F46] hover:bg-[#08785C] text-white shadow-lg shadow-[#065F46]/25 transition-all disabled:opacity-60 inline-flex items-center justify-center gap-2"
                >
                  <Lock className="w-3.5 h-3.5" />
                  Continue to Payment
                </button>
              )}
            </motion.div>
          )}

          {/* STAGE 2: LIVE COLLECTION INTERFACE - QR + INSTRUCTIONS */}
          {!loading && stage === 'pay' && daace && (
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
                  DISHA 8.2 Live Collection
                </div>
              </div>

              <div
                className="text-3xl font-extrabold text-[#1C2120] tracking-tight"
                style={{ fontVariantNumeric: 'tabular-nums' }}
              >
                {formatINR(daace.amount_paise)}
              </div>
              <p className="text-[11px] text-[#525B58] -mt-2">
                Receiving VPA: <strong className="text-[#1C2120] font-mono">{daace.receiving_vpa}</strong>
              </p>

              <div className="mx-auto w-fit p-3 rounded-2xl bg-white shadow-sm border border-[#E5E0D5]">
                <div className="flex items-center gap-2">
                  <Copy className="w-4 h-4 text-[#525B58]" />
                  <span className="text-xs font-mono text-[#1C2120] break-all">{daace.receiving_vpa}</span>
                </div>
              </div>

              <p className="text-[10px] text-[#525B58]">Copy may request optional Vision sharing. Select only a receipt window or tab; never share PINs, OTPs or payment-entry screens. Frames are checked after return. You may cancel and still pay.</p>
              <button
                type="button"
                onClick={handleCopyUpi}
                disabled={copied}
                className="w-full py-3 px-4 rounded-xl text-xs font-bold bg-white hover:bg-[#FAF8F4] border border-[#E5E0D5] text-[#1C2120] transition-all inline-flex items-center justify-center gap-2"
              >
                {copied ? (
                  <>
                    <Check className="w-4 h-4 text-[#065F46]" />
                    <span className="text-[#065F46] font-bold">UPI ID Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="w-4 h-4 text-[#525B58]" />
                    <span>Copy UPI ID ({daace.receiving_vpa})</span>
                  </>
                )}
              </button>

              <div className="text-xs text-[#525B58]">
                Payment note: <span className="font-mono font-semibold text-[#1C2120]">{daace.public_identity}</span>
              </div>
              <div className="text-xs text-[#525B58]">Receiving resource exclusively allocated to this session.</div>
              {visionStatus && <p role="status" className="text-xs text-[#525B58]">{visionStatus}</p>}
              <p className="text-xs text-[#525B58]">Awaiting authenticated bank credit.</p>
            </motion.div>
          )}

          {/* STAGE 3: OBSERVATION WINDOW - QR + SCAN & PAY + INSTRUCTIONS */}
          {!loading && stage === 'observing' && daace && (
            <motion.div
              key="stage-observing"
              initial={{ opacity: 0, y: 20, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              transition={{ duration: 0.4 }}
              className="rounded-3xl bg-[#FAF8F4]/96 backdrop-blur-xl p-6 text-center shadow-[0_28px_70px_-15px_rgba(28,33,32,0.32)] space-y-4"
            >
              <div className="flex items-center justify-between pb-2 border-b border-[#E5E0D5]">
                <div className="flex items-center gap-1.5 text-xs font-bold text-[#065F46]">
                  DISHA 8.2 Live Collection
                </div>
              </div>

              <div
                className="text-3xl font-extrabold text-[#1C2120] tracking-tight"
                style={{ fontVariantNumeric: 'tabular-nums' }}
              >
                {formatINR(daace.amount_paise)}
              </div>

              {/* Payable instructions while observation window is active */}
              {remainingSeconds !== null && remainingSeconds <= 0 ? (
                <p className="text-xs text-[#525B58]">Confirming final payment status. Please do not pay again.</p>
              ) : (
                <>
              <div className="mx-auto w-fit p-3 rounded-2xl bg-white shadow-sm border border-[#E5E0D5]">
                <div className="flex items-center gap-2">
                  <Copy className="w-4 h-4 text-[#525B58]" />
                  <span className="text-xs font-mono text-[#1C2120] break-all">{daace.receiving_vpa}</span>
                </div>
              </div>

              {qr && (
                <div className="flex flex-col items-center gap-2">
                  <img src={qr} alt="Scan to pay via UPI" className="w-36 h-36 rounded-xl bg-white shadow-sm" />
                  <p className="text-xs font-bold text-[#065F46]">Scan & Pay</p>
                </div>
              )}

              <div className="bg-[#ECFDF5] border border-[#A7F3D0]/50 rounded-2xl p-4 text-left">
                <p className="text-xs text-[#1C2120] leading-relaxed">
                  Open any UPI app (Google Pay, PhonePe, Paytm, etc.), pay to:
                </p>
                <p className="text-[10px] text-[#525B58]">Copy may request optional Vision sharing. Select only a receipt window or tab; never share PINs, OTPs or payment-entry screens. Frames are checked after return. You may cancel and still pay.</p>
                <div className="mt-2 flex items-center gap-2 bg-white p-2 rounded-xl border border-[#E5E0D5]">
                  <span className="text-xs font-mono text-[#1C2120] break-all">{daace.receiving_vpa}</span>
                  <button
                    type="button"
                    onClick={handleCopyUpi}
                    disabled={copied}
                    className="text-[10px] font-bold text-[#065F46] hover:text-[#08785C] disabled:opacity-50"
                  >
                    {copied ? 'Copied' : 'Copy'}
                  </button>
                </div>
                <p className="mt-2 text-[10px] text-[#525B58]">
                  Pay exactly {formatINR(daace.amount_paise)} to complete this session.
                </p>
              </div>
                </>
              )}

              <div className="space-y-1">
                <div className="flex justify-between text-xs text-[#525B58]">
                  <span>Observation window</span>
                  <span className="font-mono font-semibold text-[#1C2120]">
                    {remainingSeconds !== null ? formatCountdown(remainingSeconds) : '--:--'}
                  </span>
                </div>
                <div className="w-full h-1.5 bg-[#E5E0D5] rounded-full overflow-hidden">
                  <div
                    className="h-full bg-[#065F46]"
                    style={{
                      width: Math.max(0, Math.min(100, 100 - (remainingSeconds ?? 0) / OBSERVATION_WINDOW_SECONDS * 100)) + '%',
                    }}
                  />
                </div>
              </div>

              <div className="text-xs text-[#525B58]">
                Payment note: <span className="font-mono font-semibold text-[#1C2120]">{daace.public_identity}</span>
              </div>
              {visionStatus && <p role="status" className="text-xs text-[#525B58]">{visionStatus}</p>}
              <div className="text-xs text-[#525B58]">Waiting for genuine bank credit on the allocated receiving account.</div>
            </motion.div>
          )}

          {/* STAGE 3B: RTO FAILURE - Payment Failed, Request Timeout */}
          {!loading && stage === 'rto_failed' && (
            <motion.div
              key="stage-rto-failed"
              initial={{ opacity: 0, y: 15 }}
              animate={{ opacity: 1, y: 0 }}
              className="rounded-3xl bg-[#FAF8F4]/94 backdrop-blur-xl p-7 text-center shadow-xl space-y-3"
            >
              <div className="w-12 h-12 mx-auto rounded-full bg-rose-100 text-rose-600 flex items-center justify-center">
                <X className="w-6 h-6" stroke-width="2.5" />
              </div>
              <h2 className="text-lg font-bold text-[#1C2120]">Payment Failed.</h2>
              <p className="text-xs text-[#525B58] leading-relaxed">
                Request Timeout (RTO). Payment could not be confirmed within 60 seconds.
              </p>
              <button
                type="button"
                onClick={() => navigate('/')}
                className="w-full py-3 rounded-xl bg-[#065F46] text-white text-xs font-bold"
              >
                Return to Site
              </button>
            </motion.div>
          )}

          {/* STAGE 4: CERTIFIED / PAYMENT RECEIVED */}
          {!loading && stage === 'certified' && daace && (
            <motion.div
              key="stage-certified"
              initial={{ opacity: 0, scale: 0.92 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.45 }}
              className="rounded-3xl bg-[#FAF8F4]/95 backdrop-blur-xl p-7 text-center shadow-[0_28px_70px_-15px_rgba(6,95,70,0.35)] space-y-5"
            >
              <div className="flex items-center justify-center gap-1.5 text-xs font-bold text-[#065F46]">
                DISHA 8.2 Bank Credit Observed
              </div>

              <div className="w-14 h-14 mx-auto rounded-full bg-[#065F46] text-white flex items-center justify-center shadow-lg shadow-[#065F46]/30">
                <Check className="w-7 h-7 stroke-[3]" />
              </div>

              <h2 className="text-xl font-extrabold text-[#1C2120] tracking-tight">Payment Received</h2>
              <p className="text-xs text-[#065F46] font-semibold">
                Bank credit matched to this session.
              </p>

              <div className="text-[clamp(1.5rem,4vw,1.75rem)] font-extrabold text-[#065F46] tracking-tight"
                style={{ fontVariantNumeric: 'tabular-nums' }}>
                {formatINR(daace.amount_paise)}
              </div>

              <div className="space-y-2.5 text-xs text-left pt-1 border-t border-[#E5E0D5]" style={{ fontVariantNumeric: 'tabular-nums' }}>
                <div className="flex justify-between py-1.5">
                  <span className="text-[#525B58]">DAACE</span>
                  <span className="font-mono font-semibold text-[#1C2120]">{daace.public_identity}</span>
                </div>
                <div className="flex items-center justify-between py-1.5 border-b border-[#E5E0D5]">
                  <span className="flex items-center gap-1.5 text-[#065F46] font-semibold">
                    <Check className="w-3.5 h-3.5" />
                    Bank Credit Received
                  </span>
                  <span className="font-mono text-[#1C2120]">✓</span>
                </div>
                <div className="flex items-center justify-between py-1.5 border-b border-[#E5E0D5]">
                  <span className="flex items-center gap-1.5 text-[#065F46] font-semibold">
                    <Check className="w-3.5 h-3.5" />
                    RRN Received
                  </span>
                  <span className="font-mono text-[#1C2120]">✓</span>
                </div>
                <div className="flex items-center justify-between py-1.5 border-b border-[#E5E0D5]">
                  <span className="flex items-center gap-1.5 text-[#065F46] font-semibold">
                    <Check className="w-3.5 h-3.5" />
                    Payment Received
                  </span>
                  <span className="font-mono text-[#1C2120]">✓</span>
                </div>
                <div className="flex items-center justify-between py-1.5">
                  <span className="flex items-center gap-1.5 text-[#065F46] font-semibold">
                    <Check className="w-3.5 h-3.5" />
                    DAACE lifecycle
                  </span>
                  <span className="font-mono text-[#1C2120]">✓</span>
                </div>

                {daace.bank_rrn && (
                  <div className="flex justify-between py-1.5">
                    <span className="text-[#525B58]">RRN</span>
                    <span className="font-mono font-semibold text-[#1C2120]">{daace.bank_rrn}</span>
                  </div>
                )}
                {daace.bank_credit_timestamp && daace.first_copy_at && (
                  <div className="flex justify-between py-1.5">
                    <span className="text-[#525B58]">Collection Time</span>
                    <span className="font-mono font-semibold text-[#1C2120]">
                      {daace.bank_credit_timestamp - daace.first_copy_at}s
                    </span>
                  </div>
                )}
              </div>

              <div className="min-w-0 max-w-full bg-[#F0FDF4] border border-[#86EFAC]/50 rounded-2xl p-3 text-center">
                <div className="text-[10px] uppercase tracking-widest text-[#3F6212] font-bold mb-1">DAACE certificate</div>
                <div className="text-xs text-[#166534] font-semibold break-all leading-relaxed">
                  {daace.certificate_id}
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

          {/* STAGE 5: CLOSED / TIMEOUT (non-timeout closures only) */}
          {!loading && stage === 'closed' && daace && (
            <motion.div
              key="stage-closed"
              initial={{ opacity: 0, y: 15 }}
              animate={{ opacity: 1, y: 0 }}
              className="rounded-3xl bg-[#FAF8F4]/94 backdrop-blur-xl p-7 text-center shadow-xl space-y-3"
            >
              <div className="text-sm font-extrabold text-[#065F46]">DISHA 8.2</div>
              <RefreshCw className="w-9 h-9 text-[#B45309] mx-auto" />
              <h2 className="text-lg font-extrabold text-[#1C2120]">Collection Closed</h2>
              <p className="text-xs text-[#525B58]">
                {daace.state === 'RECONCILIATION_REQUIRED' ? 'This DAACE collection session requires reconciliation.'
                  : 'This DAACE collection session has closed.'}
              </p>
              <div className="text-xs text-[#525B58]">
                DAACE: <span className="font-mono font-semibold text-[#1C2120]">{daace.public_identity}</span>
              </div>
              <button
                type="button"
                onClick={() => navigate('/agenticcheckouttest')}
                className="w-full py-3 rounded-xl bg-[#065F46] text-white text-xs font-bold"
              >
                Start another test checkout
              </button>
            </motion.div>
          )}

          {/* STAGE: UNAVAILABLE / EXPIRED */}
          {!loading && (stage === 'unavailable' || stage === 'expired') && (
            <motion.div
              key="stage-error"
              initial={{ opacity: 0, y: 15 }}
              animate={{ opacity: 1, y: 0 }}
              className="rounded-3xl bg-[#FAF8F4]/94 backdrop-blur-xl p-7 text-center shadow-xl space-y-3"
            >
              <div className="w-12 h-12 mx-auto rounded-full bg-rose-100 text-rose-600 flex items-center justify-center">
                <X className="w-6 h-6" stroke-width="2.5" />
              </div>
              <h2 className="text-lg font-bold text-[#1C2120]">{stage === 'expired' ? 'Session Expired' : 'Checkout Unavailable'}</h2>
              <p className="text-xs text-[#525B58] leading-relaxed">
                {error || 'This payment session is no longer active.'}
              </p>
              {!daaceId ? (
                <div className="space-y-2 mt-4">
                  <input
                    type="text"
                    value={amountInput}
                    onChange={(e) => setAmountInput(e.target.value.replace(/[^0-9.]/g, ''))}
                    placeholder="Amount in ₹"
                    className="w-full max-w-xs px-4 py-3 rounded-xl text-center text-lg font-bold text-[#1C2120] bg-white border border-[#A7F3D0] focus:ring-2 focus:ring-[#065F46] outline-none"
                  />
                  {amountError && <p className="text-xs text-[#B45309]">{amountError}</p>}
                  <button
                    type="button"
                    disabled={startingTest || !!amountError || !amountInput.trim()}
                    onClick={startTest}
                    className="w-full py-3 rounded-2xl bg-[#065F46] text-white text-xs font-bold"
                  >
                    Pay Now
                  </button>
                </div>
              ) : (
                <button type="button" onClick={() => navigate('/agenticcheckouttest')}
                  className="w-full py-3 rounded-xl bg-[#065F46] text-white text-xs font-bold">
                  Start another test checkout
                </button>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  )
}
