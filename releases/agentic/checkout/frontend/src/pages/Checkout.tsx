import React, { useState, useEffect, useCallback, useRef } from 'react'
import { useParams } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import { Check, Copy, ShieldAlert, RefreshCw } from 'lucide-react'

import { API_ORIGIN } from '../lib/api'
import { formatINR } from '../lib/format'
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
}

type DaaceStage = 'awaiting' | 'observing' | 'certified' | 'closed' | 'unavailable'

const OBSERVATION_WINDOW_SECONDS = 120

function formatCountdown(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  const m = Math.floor(s / 60)
  const r = s % 60
  return `${m}:${String(r).padStart(2, '0')}`
}

export const Checkout: React.FC = () => {
  const { orderId: routeDaaceId } = useParams<{ orderId: string }>()
  const daaceId = routeDaaceId || ''

  const [daace, setDaace] = useState<DaaceInstance | null>(null)
  const [stage, setStage] = useState<DaaceStage>('awaiting')
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const clearPoll = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

  const fetchDaace = useCallback(async () => {
    if (!daaceId) {
      setStage('unavailable')
      setError('Missing payment session reference.')
      setLoading(false)
      return
    }
    try {
      setLoading(true)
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
      const data: DaaceInstance = await res.json()
      setDaace(data)

      if (data.bank_rrn && (data.state === 'CERTIFIED' || data.state === 'CREDIT_MATCHED' || data.state === 'CLOSED')) {
        setStage('certified')
        clearPoll()
      } else if (data.terminal || data.state === 'CLOSED' || data.state === 'TIMEOUT' || data.state === 'RECONCILIATION_REQUIRED') {
        setStage('closed')
        clearPoll()
      } else if (data.state === 'OBSERVING' || data.first_copy_at) {
        setStage('observing')
      } else {
        setStage('awaiting')
      }
    } catch {
      setStage('unavailable')
      setError('Unable to reach DISHA 8.2.')
    } finally {
      setLoading(false)
    }
  }, [daaceId, clearPoll])

  useEffect(() => {
    fetchDaace()
  }, [fetchDaace])

  // Poll for state transitions while the collection is active.
  useEffect(() => {
    if (stage === 'certified' || stage === 'closed' || stage === 'unavailable' || loading) return
    clearPoll()
    pollRef.current = setInterval(fetchDaace, 3000)
    return () => clearPoll()
  }, [stage, fetchDaace, loading, clearPoll])

  const handleCopyUpi = async () => {
    if (!daace?.receiving_vpa || !daaceId) return
    try {
      await navigator.clipboard.writeText(daace.receiving_vpa)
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

  // Compute remaining observation time from the authoritative server window end.
  const remainingSeconds = (() => {
    if (!daace?.observation_window_ends_at) return null
    return daace.observation_window_ends_at - Math.floor(Date.now() / 1000)
  })()

  return (
    <div
      className="relative h-[100dvh] w-full overflow-hidden flex items-center justify-center px-4"
      style={{
        paddingTop: 'max(12px, env(safe-area-inset-top))',
        paddingBottom: 'max(12px, env(safe-area-inset-bottom))',
        fontFamily: "'Manrope', 'Plus Jakarta Sans', system-ui, sans-serif",
      }}
    >
      <HimalayanScene celebrating={stage === 'certified'} />

      <div className="relative z-10 w-full max-w-[390px] max-h-full overflow-y-auto">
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
              <p className="mt-3 text-xs text-[#525B58]">Preparing your payment session…</p>
            </motion.div>
          )}

          {/* DAACE COLLECTION SESSION */}
          {!loading && stage === 'awaiting' && daace && (
            <motion.div
              key="stage-awaiting"
              initial={{ opacity: 0, y: 18, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -14, scale: 0.97 }}
              transition={{ duration: 0.35 }}
              className="rounded-3xl bg-[#FAF8F4]/94 backdrop-blur-xl p-6 text-center shadow-[0_28px_70px_-15px_rgba(28,33,32,0.32)] space-y-4"
            >
              <div className="text-sm font-extrabold tracking-tight text-[#065F46]">DISHA 8.2</div>
              <SecurityEmblem3D verified />

              <h1 className="mt-2 text-[clamp(1.1rem,3vw,1.25rem)] font-extrabold text-[#1C2120] tracking-tight">
                Collection Session
              </h1>

              <div className="text-[clamp(1.75rem,5vw,2.25rem)] font-extrabold text-[#1C2120] tracking-tight"
                style={{ fontVariantNumeric: 'tabular-nums' }}>
                {formatINR(daace.amount_paise)}
              </div>

              <div className="mx-auto w-fit p-3 rounded-2xl bg-white shadow-sm border border-[#E5E0D5]">
                <div className="flex items-center gap-2">
                  <Copy className="w-4 h-4 text-[#525B58]" />
                  <span className="text-xs font-mono text-[#1C2120] break-all">{daace.receiving_vpa}</span>
                </div>
              </div>

              <button
                type="button"
                onClick={handleCopyUpi}
                disabled={copied}
                className="w-full py-3.5 px-4 rounded-2xl text-xs font-bold bg-[#065F46] hover:bg-[#08785C] text-white shadow-md shadow-[#065F46]/20 transition-all disabled:opacity-60 inline-flex items-center justify-center gap-2"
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

              <div className="text-xs text-[#525B58]">
                DAACE: <span className="font-mono font-semibold text-[#1C2120]">{daace.public_identity}</span>
              </div>
              <div className="text-xs text-[#525B58]">Receiving resource exclusively allocated to this session.</div>
            </motion.div>
          )}

          {/* OBSERVATION WINDOW */}
          {!loading && stage === 'observing' && daace && (
            <motion.div
              key="stage-observing"
              initial={{ opacity: 0, y: 18, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              transition={{ duration: 0.4 }}
              className="rounded-3xl bg-[#FAF8F4]/94 backdrop-blur-xl p-6 text-center shadow-[0_28px_70px_-15px_rgba(28,33,32,0.32)] space-y-4"
            >
              <div className="text-sm font-extrabold tracking-tight text-[#065F46]">DISHA 8.2</div>

              <div className="text-[clamp(1.75rem,5vw,2.25rem)] font-extrabold text-[#1C2120] tracking-tight"
                style={{ fontVariantNumeric: 'tabular-nums' }}>
                {formatINR(daace.amount_paise)}
              </div>

              <div className="mx-auto w-fit p-3 rounded-2xl bg-white shadow-sm border border-[#E5E0D5]">
                <div className="flex items-center gap-2">
                  <Copy className="w-4 h-4 text-[#525B58]" />
                  <span className="text-xs font-mono text-[#1C2120] break-all">{daace.receiving_vpa}</span>
                </div>
              </div>

              <div className="space-y-1">
                <div className="flex justify-between text-xs text-[#525B58]">
                  <span>Observing payment</span>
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
                DAACE: <span className="font-mono font-semibold text-[#1C2120]">{daace.public_identity}</span>
              </div>
              <div className="text-xs text-[#525B58]">Waiting for authenticated bank credit on the allocated receiving account.</div>
            </motion.div>
          )}

          {/* CERTIFIED / PAYMENT RECEIVED */}
          {!loading && stage === 'certified' && daace && (
            <motion.div
              key="stage-certified"
              initial={{ opacity: 0, scale: 0.92 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.45 }}
              className="rounded-3xl bg-[#FAF8F4]/95 backdrop-blur-xl p-7 text-center shadow-[0_28px_70px_-15px_rgba(6,95,70,0.35)] space-y-5"
            >
              <div className="text-sm font-extrabold tracking-tight text-[#065F46]">DISHA 8.2</div>

              <div className="w-14 h-14 mx-auto rounded-full bg-[#065F46] text-white flex items-center justify-center shadow-lg shadow-[#065F46]/30">
                <Check className="w-7 h-7 stroke-[3]" />
              </div>

              <h2 className="text-xl font-extrabold text-[#1C2120] tracking-tight">Payment Received</h2>

              <div className="text-[clamp(1.5rem,4vw,1.75rem)] font-extrabold text-[#065F46] tracking-tight"
                style={{ fontVariantNumeric: 'tabular-nums' }}>
                {formatINR(daace.amount_paise)}
              </div>

              <div className="space-y-2.5 text-xs text-left pt-1" style={{ fontVariantNumeric: 'tabular-nums' }}>
                <div className="flex justify-between py-2 border-b border-[#E5E0D5]">
                  <span className="text-[#525B58]">DAACE</span>
                  <span className="font-mono font-semibold text-[#1C2120]">{daace.public_identity}</span>
                </div>
                <div className="flex items-center justify-between py-2 border-b border-[#E5E0D5]">
                  <span className="flex items-center gap-1.5 text-[#065F46] font-semibold">
                    <Check className="w-3.5 h-3.5" />
                    Bank Credit Received
                  </span>
                  <span className="font-mono text-[#1C2120]">✓</span>
                </div>
                <div className="flex items-center justify-between py-2 border-b border-[#E5E0D5]">
                  <span className="flex items-center gap-1.5 text-[#065F46] font-semibold">
                    <Check className="w-3.5 h-3.5" />
                    RRN Received
                  </span>
                  <span className="font-mono text-[#1C2120]">✓</span>
                </div>
                <div className="flex items-center justify-between py-2 border-b border-[#E5E0D5]">
                  <span className="flex items-center gap-1.5 text-[#065F46] font-semibold">
                    <Check className="w-3.5 h-3.5" />
                    Payment Received
                  </span>
                  <span className="font-mono text-[#1C2120]">✓</span>
                </div>
                <div className="flex items-center justify-between py-2">
                  <span className="flex items-center gap-1.5 text-[#065F46] font-semibold">
                    <Check className="w-3.5 h-3.5" />
                    DAACE lifecycle
                  </span>
                  <span className="font-mono text-[#1C2120]">✓</span>
                </div>

                {daace.bank_rrn && (
                  <div className="flex justify-between py-2">
                    <span className="text-[#525B58]">RRN</span>
                    <span className="font-mono font-semibold text-[#1C2120]">{daace.bank_rrn}</span>
                  </div>
                )}
                {daace.bank_credit_timestamp && daace.first_copy_at && (
                  <div className="flex justify-between py-2">
                    <span className="text-[#525B58]">Collection Time</span>
                    <span className="font-mono font-semibold text-[#1C2120]">
                      {daace.bank_credit_timestamp - daace.first_copy_at}s
                    </span>
                  </div>
                )}
              </div>

              <div className="bg-[#F0FDF4] border border-[#86EFAC]/50 rounded-2xl p-3 text-center">
                <div className="text-[10px] uppercase tracking-widest text-[#3F6212] font-bold mb-1">DAACE certificate</div>
                <div className="text-xs text-[#166534] font-semibold">
                  {daace.certificate_id || 'Not issued'}
                </div>
              </div>
            </motion.div>
          )}

          {/* CLOSED / TIMEOUT */}
          {!loading && stage === 'closed' && daace && (
            <motion.div
              key="stage-closed"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              className="rounded-3xl bg-[#FAF8F4]/94 backdrop-blur-xl p-7 text-center shadow-xl space-y-3"
            >
              <div className="text-sm font-extrabold text-[#065F46]">DISHA 8.2</div>
              <RefreshCw className="w-9 h-9 text-[#B45309] mx-auto" />
              <h2 className="text-lg font-extrabold text-[#1C2120]">Collection Closed</h2>
              <p className="text-xs text-[#525B58]">
                {daace.state === 'TIMEOUT' ? 'Observation window elapsed without authenticated bank credit.'
                  : 'This DAACE collection session has closed.'}
              </p>
              <div className="text-xs text-[#525B58]">
                DAACE: <span className="font-mono font-semibold text-[#1C2120]">{daace.public_identity}</span>
              </div>
            </motion.div>
          )}

          {/* UNAVAILABLE */}
          {!loading && stage === 'unavailable' && (
            <motion.div
              key="stage-unavailable"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              className="rounded-3xl bg-[#FAF8F4]/94 backdrop-blur-xl p-7 text-center shadow-xl space-y-3"
            >
              <div className="text-sm font-extrabold text-[#065F46]">DISHA 8.2</div>
              <ShieldAlert className="w-9 h-9 text-[#B45309] mx-auto" />
              <h2 className="text-lg font-extrabold text-[#1C2120]">Session Unavailable</h2>
              <p className="text-xs text-[#525B58]">{error || 'This payment session cannot proceed.'}</p>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  )
}
