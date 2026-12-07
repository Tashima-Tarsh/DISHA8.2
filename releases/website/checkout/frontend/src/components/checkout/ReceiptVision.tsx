import { useEffect, useRef, useState } from 'react'
import { API_ORIGIN } from '../../lib/api'

type Props = { daaceId: string; deadline: number }

const messages: Record<string, string> = {
  VISUAL_MATCH: 'Receipt details visually match. Awaiting independent bank confirmation.',
  SENSITIVE_CONTENT_REJECTED: 'Receipt contains private information. Do not share PINs, OTPs, balances or account numbers.',
  SUCCESS_UNCONFIRMED: 'A successful payment was not recognized.',
  AMOUNT_UNCONFIRMED: 'The amount could not be matched.',
  RECIPIENT_UNCONFIRMED: 'The recipient could not be matched.',
  REFERENCE_UNCONFIRMED: 'The transaction reference could not be recognized.',
}

export function ReceiptVision({ daaceId, deadline }: Props) {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [preview, setPreview] = useState<{ blob: Blob; url: string } | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const active = useRef(false)
  const supported = typeof navigator.mediaDevices?.getDisplayMedia === 'function'

  useEffect(() => {
    active.current = true
    return () => {
      active.current = false
      streamRef.current?.getTracks().forEach(track => track.stop())
      abortRef.current?.abort()
    }
  }, [])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview.url) }, [preview])

  async function selectReceipt() {
    if (busy || !supported || Date.now() >= deadline * 1000) return
    setBusy(true)
    setMessage('')
    setPreview(null)
    let stream: MediaStream | null = null
    let timer: ReturnType<typeof setTimeout> | undefined
    const video = document.createElement('video')
    try {
      // Explicit click and browser source chooser. No background screen capture.
      stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false })
      if (!active.current || Date.now() >= deadline * 1000) return
      streamRef.current = stream
      const track = stream.getVideoTracks()[0]
      if (!track || !['window', 'browser'].includes(track.getSettings().displaySurface || '')) {
        throw new Error('Select only the receipt window or tab, not the entire screen.')
      }
      video.muted = true
      video.playsInline = true
      video.srcObject = stream
      await Promise.race([
        video.play(),
        new Promise<never>((_, reject) => { timer = setTimeout(() => reject(new Error('Receipt preview unavailable.')), 4000) }),
      ])
      if (!video.videoWidth || !video.videoHeight) throw new Error('Receipt preview unavailable.')
      const canvas = document.createElement('canvas')
      const scale = Math.min(1, 1800 / Math.max(video.videoWidth, video.videoHeight))
      canvas.width = Math.max(1, Math.round(video.videoWidth * scale))
      canvas.height = Math.max(1, Math.round(video.videoHeight * scale))
      const context = canvas.getContext('2d')
      if (!context) throw new Error('Receipt preview unavailable.')
      context.drawImage(video, 0, 0, canvas.width, canvas.height)
      const blob = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.85))
      canvas.width = canvas.height = 0
      if (!blob || blob.size > 4 * 1024 * 1024) throw new Error('Receipt preview unavailable.')
      if (active.current && Date.now() < deadline * 1000) setPreview({ blob, url: URL.createObjectURL(blob) })
    } catch (error) {
      if (active.current) setMessage(error instanceof Error ? error.message : 'Receipt sharing was not available.')
    } finally {
      if (timer) clearTimeout(timer)
      stream?.getTracks().forEach(track => track.stop())
      streamRef.current = null
      video.srcObject = null
      if (active.current) setBusy(false)
    }
  }

  async function analyzeReceipt() {
    if (!preview || busy || Date.now() >= deadline * 1000) return
    setBusy(true)
    setMessage('')
    const controller = new AbortController()
    abortRef.current = controller
    try {
      const res = await fetch(API_ORIGIN + '/api/daace/' + encodeURIComponent(daaceId) + '/vision/receipt', {
        method: 'POST',
        headers: { 'Content-Type': 'image/jpeg' },
        body: preview.blob,
        cache: 'no-store',
        signal: controller.signal,
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error('Receipt observation unavailable or expired.')
      if (active.current) setMessage(messages[data.decision] || 'Receipt could not be recognized.')
    } catch {
      if (active.current) setMessage('Receipt observation unavailable or expired.')
    } finally {
      if (active.current) {
        setPreview(null)
        setBusy(false)
      }
    }
  }

  return (
    <div className="text-left space-y-2 rounded-xl border border-[#E5E0D5] p-3">
      <p className="text-xs font-semibold text-[#1C2120]">Optional receipt Vision</p>
      {!supported ? (
        <p className="text-[10px] text-[#525B58]">This browser cannot share a receipt window. Bank confirmation continues.</p>
      ) : (
        <>
          <p className="text-[10px] text-[#525B58]">After paying, select only the completed receipt window or tab. Never share a PIN, OTP, balance or other private information. Review before sending. This is not payment confirmation.</p>
          {preview ? (
            <>
              <img src={preview.url} alt="Local receipt preview" className="max-h-40 max-w-full mx-auto rounded" />
              <button type="button" disabled={busy} onClick={analyzeReceipt} className="text-xs font-bold text-[#065F46]">Analyze this receipt</button>
              <button type="button" disabled={busy} onClick={() => setPreview(null)} className="ml-3 text-xs text-[#525B58]">Discard</button>
            </>
          ) : (
            <button type="button" disabled={busy} onClick={selectReceipt} className="text-xs font-bold text-[#065F46] disabled:opacity-50">{busy ? 'Preparing receipt…' : 'Select receipt window'}</button>
          )}
        </>
      )}
      {message && <p role="status" className="text-xs text-[#525B58]">{message}</p>}
    </div>
  )
}
