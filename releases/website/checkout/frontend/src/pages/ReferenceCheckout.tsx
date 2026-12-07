import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import QRCode from 'qrcode'
import { API_ORIGIN } from '../lib/api'
import { formatINR } from '../lib/format'
import { buildDirectUpiUri } from '../lib/directUpiUri'

interface Order {
  amount_minor: number
  upi_id: string
  payment_reference: string
  status: 'PENDING' | 'PAID' | 'EXPIRED'
  rrn: string | null
}

export function ReferenceCheckout() {
  const { orderId } = useParams()
  const [order, setOrder] = useState<Order | null>(null)
  const [qr, setQr] = useState('')
  const [qrError, setQrError] = useState(false)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    setOrder(null)
    setError('')
    if (!orderId) return
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      try {
        const result = await fetch(API_ORIGIN + '/api/checkout/order/' + encodeURIComponent(orderId ?? ''), {
          cache: 'no-store', signal: controller.signal,
        })
        if (result.status === 404) {
          setError('Payment link not found.')
          return
        }
        if (!result.ok) throw new Error('Checkout unavailable')
        const data: Order = await result.json()
        setError('')
        setOrder(data)
        if (data.status !== 'PENDING') return
      } catch {
        if (controller.signal.aborted) return
        setError('Unable to refresh the payment status. Retrying.')
      }
      if (!controller.signal.aborted) timer = setTimeout(poll, 3000)
    }
    void poll()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [orderId])

  const upiId = order?.upi_id
  const amount = order?.amount_minor
  const reference = order?.payment_reference
  const status = order?.status
  useEffect(() => {
    let active = true
    setQr('')
    setQrError(false)
    setCopied(false)
    if (status === 'PENDING' && upiId && amount && reference) {
      void Promise.resolve().then(() => buildDirectUpiUri(upiId, amount, reference))
        .then(uri => QRCode.toDataURL(uri, { width: 220, margin: 2, errorCorrectionLevel: 'H' }))
        .then(data => { if (active) setQr(data) })
        .catch(() => { if (active) setQrError(true) })
    }
    return () => { active = false }
  }, [upiId, amount, reference, status])

  return (
    <main className="min-h-[100dvh] grid place-items-center bg-[#FAF8F4] px-4">
      <section className="disha-card w-full max-w-sm p-6 text-center space-y-3">
        <h1 className="text-xl font-bold">{status === 'PAID' ? 'Payment Received' : 'UPI Checkout'}</h1>
        {error && <p role="status">{error}</p>}
        {!order && !error && <p>Loading payment link.</p>}
        {status === 'PAID' && <p>RRN {order?.rrn}</p>}
        {status === 'EXPIRED' && <p>This payment link has expired.</p>}
        {status === 'PENDING' && order && <>
          <p className="text-2xl font-bold">{formatINR(order.amount_minor)}</p>
          {qr && <img src={qr} className="mx-auto w-44 h-44" alt="Scan this UPI payment QR" />}
          {qrError && <p role="status">QR unavailable. Use the exact payment details below.</p>}
          <button type="button" className="underline" onClick={() => {
            void navigator.clipboard.writeText(order.upi_id).then(() => setCopied(true)).catch(() => setCopied(false))
          }}>{copied ? 'UPI ID copied' : 'Copy UPI ID'} ({order.upi_id})</button>
          <p>Use this exact payment note if entering the payment manually.</p>
          <p className="font-mono font-semibold">{order.payment_reference}</p>
          <p role="status">Waiting for the bank notification.</p>
        </>}
      </section>
    </main>
  )
}
