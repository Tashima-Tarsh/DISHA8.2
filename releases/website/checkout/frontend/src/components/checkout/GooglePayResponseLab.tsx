import { useRef, useState } from 'react'
import { API_ORIGIN } from '../lib/api'

type Session = {
  id: string
  receiving_vpa: string
  amount_paise: number
  public_identity: string
}
type Diagnostic = {
  signature_verified: boolean
  order_bound: boolean
  financially_verified: boolean
  provider_status: string | null
  transaction_id: string | null
  reason: string
}

export function GooglePayResponseLab({ session, active }: { session: Session; active: boolean }) {
  const [name, setName] = useState('')
  const [mcc, setMcc] = useState('')
  const [message, setMessage] = useState('')
  const [result, setResult] = useState<Diagnostic | null>(null)
  const [busy, setBusy] = useState(false)
  const launched = useRef(false)
  const storageKey = 'disha:gpay-lab:' + session.id

  async function pay() {
    if (launched.current || !active || busy) return
    if (!name.trim() || !/^\d{4}$/.test(mcc)) {
      setMessage('Enter the actual registered payee name and bank-assigned MCC.')
      return
    }
    if (!window.isSecureContext || typeof window.PaymentRequest !== 'function') {
      setMessage('Payment Request unavailable. Use Android Chrome with Google Pay installed.')
      return
    }
    try {
      if (sessionStorage.getItem(storageKey)) {
        setMessage('Already attempted. Check your bank before creating a new checkout; do not pay twice.')
        return
      }
      sessionStorage.setItem(storageKey, 'attempted')
    } catch {
      setMessage('Cannot establish one-attempt protection in this browser.')
      return
    }
    launched.current = true
    setBusy(true)
    setMessage('Waiting for Google Pay response. Do not pay again.')
    let response: PaymentResponse | undefined
    try {
      const amount = (session.amount_paise / 100).toFixed(2)
      const request = new PaymentRequest([{
        supportedMethods: 'https://tez.google.com/pay',
        data: { pa: session.receiving_vpa, pn: name.trim(), mc: mcc,
          tr: session.public_identity, tn: session.public_identity,
          url: window.location.origin + window.location.pathname },
      }], { total: { label: 'DISHA payment test', amount: { currency: 'INR', value: amount } } })
      response = await request.show()
      const details = response.details as Record<string, unknown>
      const data = {
        tezResponse: typeof details?.tezResponse === 'string' ? details.tezResponse : '',
        signature: typeof details?.signature === 'string' ? details.signature : '',
        signatureKeyId: typeof details?.signatureKeyId === 'string' ? details.signatureKeyId : '',
      }
      const reply = await fetch(API_ORIGIN + '/api/daace/' + encodeURIComponent(session.id) + '/google-pay-response', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
      })
      if (!reply.ok) throw new Error('Diagnostic endpoint returned HTTP ' + reply.status)
      const diagnostic: Diagnostic = await reply.json()
      setResult(diagnostic)
      setMessage('Server response received. Bank confirmation is separate; do not repeat payment.')
    } catch (error) {
      setMessage('Test did not complete: ' + (error instanceof Error ? error.message : 'Unknown error') + '. Check your bank before retrying.')
    } finally {
      // Unknown is deliberate: this lab is not a settlement authority.
      if (response) await response.complete('unknown').catch(() => {})
      setBusy(false)
    }
  }

  return <section className="mt-3 rounded-2xl bg-white p-4 text-sm text-[#1C2120] space-y-2">
    <h2 className="font-bold">Google Pay signed-response test</h2>
    <p className="text-xs">Experimental real-payment test. Use the actual bank-registered merchant details. Do not use the QR or copy payment separately for this session.</p>
    <label className="block text-xs">Registered payee name
      <input className="block w-full border rounded p-2" value={name} maxLength={100} onChange={e => setName(e.target.value)} disabled={busy || launched.current} />
    </label>
    <label className="block text-xs">Actual merchant category code (MCC)
      <input className="block w-full border rounded p-2" value={mcc} maxLength={4} inputMode="numeric" onChange={e => setMcc(e.target.value)} disabled={busy || launched.current} />
    </label>
    <button type="button" className="w-full rounded bg-[#065F46] text-white p-2 disabled:opacity-50"
      onClick={() => void pay()} disabled={!active || busy || launched.current || !name.trim() || !/^\d{4}$/.test(mcc)}>Test Google Pay</button>
    {message && <p role="status" className="text-xs break-words">{message}</p>}
    {result && <dl className="text-xs break-all">
      <dt>Signature</dt><dd>{result.signature_verified ? 'PASS' : 'FAIL'}</dd>
      <dt>Order binding</dt><dd>{result.order_bound ? 'PASS' : 'FAIL'}</dd>
      <dt>Provider status</dt><dd>{result.provider_status ?? 'Unknown'}</dd>
      <dt>UPI transaction ID (not bank RRN)</dt><dd>{result.transaction_id ?? 'Unavailable'}</dd>
      <dt>Diagnostic</dt><dd>{result.reason}</dd>
      <dt>Bank confirmation</dt><dd>Not established by this diagnostic</dd>
    </dl>}
  </section>
}
