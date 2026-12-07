/**
 * DAACE receipt observation, migrated from the legacy automatic capture loop.
 * A browser-selected receipt window/tab is required. No capture while the
 * checkout is hidden or unfocused, before a return, or after the deadline.
 * This is informational only; it never certifies a bank payment.
 */
import { API_ORIGIN } from './api'

type Options = {
  daaceId: string
  deadline: number
  copied: Promise<void>
  onStatus: (status: string) => void
  onObserved: () => void
}

export function startReceiptObservation({ daaceId, deadline, copied, onStatus, onObserved }: Options): () => void {
  const sent = new Set<string>()
  // Fixed event names only. Never transmit screen content, browser details or RRN.
  const report = (event: string) => {
    if (sent.has(event)) return
    sent.add(event)
    void fetch(API_ORIGIN + '/api/daace/' + encodeURIComponent(daaceId) + '/vision/diagnostic/' + event, {
      method: 'POST', cache: 'no-store', keepalive: true,
    }).catch(() => {})
  }
  report('VISION_TRIGGERED')
  const media = navigator.mediaDevices
  if (!window.isSecureContext || typeof media?.getDisplayMedia !== 'function') {
    report('VISION_UNSUPPORTED')
    onStatus('Vision unavailable on this browser.')
    return () => {}
  }
  if (deadline * 1000 <= Date.now()) { report('VISION_EXPIRED'); return () => {} }

  let active = true
  let ready = false
  let copyComplete = false
  let away = false
  let returned = false
  let busy = false
  let stream: MediaStream | null = null
  let interval: ReturnType<typeof setInterval> | undefined
  let deadlineTimer: ReturnType<typeof setTimeout> | undefined
  let videoTimer: ReturnType<typeof setTimeout> | undefined
  let controller: AbortController | null = null
  const video = document.createElement('video')
  video.muted = true
  video.playsInline = true

  const inWindow = () => active && Date.now() < deadline * 1000
  const foreground = () => document.visibilityState === 'visible' && document.hasFocus()

  function stop() {
    if (!active) return
    active = false
    report('VISION_STOPPED')
    if (interval !== undefined) clearInterval(interval)
    if (deadlineTimer !== undefined) clearTimeout(deadlineTimer)
    if (videoTimer !== undefined) clearTimeout(videoTimer)
    controller?.abort()
    stream?.getTracks().forEach(track => track.stop())
    video.pause()
    video.srcObject = null
    document.removeEventListener('visibilitychange', onVisibility)
    window.removeEventListener('blur', onAway)
    window.removeEventListener('focus', onReturn)
    window.removeEventListener('pagehide', stop)
  }

  async function capture() {
    if (!inWindow()) { stop(); return }
    if (!ready || !copyComplete || !returned || !foreground() || busy) return
    if (!video.videoWidth || !video.videoHeight) return
    busy = true
    const canvas = document.createElement('canvas')
    try {
      const scale = Math.min(1, 1280 / video.videoWidth, 1800 / video.videoHeight)
      canvas.width = Math.max(1, Math.round(video.videoWidth * scale))
      canvas.height = Math.max(1, Math.round(video.videoHeight * scale))
      const context = canvas.getContext('2d', { alpha: false })
      if (!context) return
      context.drawImage(video, 0, 0, canvas.width, canvas.height)
      const frame = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.8))
      // Discard a frame if the browser lost focus while it was being encoded.
      if (!frame || frame.size > 4 * 1024 * 1024 || !inWindow() || !foreground()) return
      report('VISION_FRAME_SENT')
      controller = new AbortController()
      const response = await fetch(API_ORIGIN + '/api/daace/' + encodeURIComponent(daaceId) + '/vision/receipt', {
        method: 'POST', cache: 'no-store',
        headers: { 'Content-Type': 'image/jpeg' },
        body: frame, signal: controller.signal,
      })
      if (!inWindow() || !foreground()) return
      if (response.status === 404 || response.status === 410) { report('VISION_HTTP_REJECTED'); stop(); return }
      if (!response.ok) {
        report('VISION_HTTP_REJECTED')
        onStatus('Vision observation temporarily unavailable.')
        return
      }
      const result = await response.json()
      if (!inWindow() || !foreground()) return
      if (result.decision === 'SENSITIVE_CONTENT_REJECTED') {
        onStatus('Vision stopped: private content detected.')
        stop()
      } else if (result.decision === 'VISUAL_MATCH') {
        onStatus('Vision receipt observed; awaiting bank confirmation.')
        stop()
        onObserved()
      } else {
        onStatus('Vision checking the selected receipt.')
      }
    } catch {
      if (inWindow()) { report('VISION_FRAME_FAILED'); onStatus('Vision observation temporarily unavailable.') }
    } finally {
      canvas.width = canvas.height = 0
      controller = null
      busy = false
    }
  }

  function onAway() {
    if (!ready || !copyComplete || !inWindow()) return
    if (returned) {
      onStatus('Vision sharing stopped.')
      stop()
    } else {
      away = true
      report('VISION_BROWSER_AWAY')
    }
  }

  function onReturn() {
    if (!inWindow() || !ready || !copyComplete || !away || returned || !foreground()) return
    returned = true
    report('VISION_BROWSER_RETURNED')
    void capture()
    interval = setInterval(() => { void capture() }, 2500)
  }

  function onVisibility() {
    if (document.visibilityState === 'hidden') onAway()
    else onReturn()
  }

  document.addEventListener('visibilitychange', onVisibility)
  window.addEventListener('blur', onAway)
  window.addEventListener('focus', onReturn)
  window.addEventListener('pagehide', stop)
  deadlineTimer = setTimeout(stop, Math.max(0, deadline * 1000 - Date.now()))

  void copied.then(() => { copyComplete = true }, () => { stop() })
  // This call is synchronous with the existing Copy button's user gesture.
  // The browser picker is mandatory and may be cancelled by the payer.
  try {
    report('VISION_PERMISSION_REQUESTED')
    const permission = media.getDisplayMedia({ video: true, audio: false })
    void permission.then(async selected => {
      if (!inWindow()) { selected.getTracks().forEach(track => track.stop()); return }
      stream = selected
      const track = selected.getVideoTracks()[0]
      const surface = track?.getSettings().displaySurface
      if (!track || (surface !== 'browser' && surface !== 'window')) {
        report('VISION_SOURCE_REJECTED')
        onStatus('Vision requires a receipt window or tab; full-screen sharing stopped.')
        stop()
        return
      }
      track.addEventListener('ended', () => {
        if (active) onStatus('Vision sharing ended.')
        stop()
      }, { once: true })
      video.srcObject = selected
      try {
        await Promise.race([
          video.play(),
          new Promise<never>((_, reject) => { videoTimer = setTimeout(() => reject(new Error('Video unavailable')), 4000) }),
        ])
      } finally {
        if (videoTimer !== undefined) clearTimeout(videoTimer)
      }
      if (!inWindow()) { stop(); return }
      ready = true
      report('VISION_CAPTURE_STARTED')
      onStatus('Vision authorized. Waiting for payment return.')
      if (!foreground()) onAway()
    }).catch(() => {
      if (active) { report('VISION_CAPTURE_FAILED'); onStatus('Vision sharing declined or unavailable.') }
      stop()
    })
  } catch {
    if (active) { report('VISION_CAPTURE_FAILED'); onStatus('Vision sharing unavailable.') }
    stop()
  }
  return stop
}
