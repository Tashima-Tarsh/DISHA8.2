import React, { useState } from 'react'
import { OperationsTopology } from './OperationsTopology'
import { formatINR, formatDateTimeIN } from '../../lib/format'

export interface DaaceHistoryData {
  rows: { session_id: string; amount_paise: number; currency: string; state: string; terminal: boolean; created_at: number; updated_at: number; closed_at?: number | null; certified_at: number | null; certified_rrn: string | null; evidence_status: string; callback_status: string }[]
  generated_at: number
  limit: number
}
export function DaaceHistory({data, isError, isLoading, isFetching, refresh}: {
  data?: DaaceHistoryData; isError: boolean; isLoading: boolean; isFetching: boolean; refresh: () => void
}) {
  const rows = data?.rows || []
  const [selectedId, setSelectedId] = useState('')
  const selected = rows.find(row => row.session_id === selectedId) || rows[0]
  return <section className="disha-card p-5 space-y-4">
    <div className="flex items-center justify-between gap-3">
      <div><h2 className="disha-saas-heading text-base font-bold">DAACE Operations</h2>
        <p className="text-xs text-[#525B58]">Recorded session lifecycle and bank-credit evidence. Callback delivery is separate.</p></div>
      <button type="button" disabled={isFetching} onClick={refresh} className="px-3 py-2 rounded-xl border border-[#E5E0D5] text-xs font-semibold">Refresh</button>
    </div>
    {isError ? <p role="alert" className="text-xs text-[#B45309]">DAACE history unavailable.</p> : isLoading ? <p className="text-xs">Loading sessions…</p> : <>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
        {[
          ['Recorded sessions', rows.length],
          ['Certified bank credits', rows.filter(r=>r.evidence_status==='BANK_CREDIT_CERTIFIED').length],
          ['Timed out', rows.filter(r=>r.state==='TIMEOUT').length],
          ['Closed lifecycle', rows.filter(r=>r.terminal).length],
        ].map(([label,value])=><div key={label} className="p-3 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]"><div className="text-xs text-[#525B58]">{label}</div><div className="text-xl font-bold">{value}</div></div>)}
      </div>
      {selected && <div className="space-y-3">
        <label className="block text-xs font-semibold text-[#525B58]">Inspect recorded DAACE lifecycle
          <select value={selected.session_id} onChange={event=>setSelectedId(event.target.value)}
            className="mt-2 block w-full rounded-xl border border-[#E5E0D5] bg-white p-3 font-mono text-xs">
            {rows.map(row=><option key={row.session_id} value={row.session_id}>{row.session_id} · {row.state}</option>)}
          </select>
        </label>
        <OperationsTopology title="DAACE session record" nodes={[
          {id:'created',label:'Created',status:formatDateTimeIN(selected.created_at),tone:'recorded'},
          {id:'evidence',label:'Evidence',status:selected.certified_at?'Certificate recorded':'No certificate recorded',tone:selected.certified_at?'recorded':'unknown'},
          {id:'state',label:'Lifecycle',status:selected.state,tone:selected.state==='TIMEOUT'?'attention':'recorded'},
          {id:'closed',label:'Closed',status:selected.closed_at?formatDateTimeIN(selected.closed_at):'No closure recorded',tone:selected.closed_at?'recorded':'unknown'},
          {id:'callback',label:'Callback',status:selected.callback_status.replace(/_/g,' '),tone:selected.callback_status==='DELIVERED'?'recorded':selected.callback_status==='FAILED'?'attention':'unknown'},
        ]}/>
        <p className="text-xs text-[#525B58]">Recorded session timestamps and outcomes. This is not a live process or receipt-delivery monitor.</p>
      </div>}
      {!rows.length ? <p className="text-xs text-[#525B58]">No DAACE sessions recorded.</p> : <div className="overflow-x-auto">
        <table className="w-full text-xs text-left">
          <thead className="bg-[#FAF8F4] text-[#525B58]"><tr>{['Session','Amount','Evidence','RRN','Lifecycle','Created','Closed','Outgoing callback'].map(h=><th key={h} className="p-3">{h}</th>)}</tr></thead>
          <tbody>{rows.map(s=><tr key={s.session_id} className="border-b border-[#E5E0D5]">
            <td className="p-3 font-mono break-all">{s.session_id}</td><td className="p-3">{s.currency==='INR'?formatINR(s.amount_paise):s.currency}</td>
            <td className="p-3 font-semibold">{s.evidence_status==='BANK_CREDIT_CERTIFIED'?'Bank credit certified':s.evidence_status==='TIMEOUT'?'Timed out':'No certificate recorded'}</td>
            <td className="p-3 font-mono">{s.certified_rrn||'—'}</td><td className="p-3">{s.state}</td>
            <td className="p-3">{formatDateTimeIN(s.created_at)}</td><td className="p-3">{formatDateTimeIN(s.closed_at)}</td>
            <td className="p-3">{s.callback_status.replace(/_/g,' ')}</td>
          </tr>)}</tbody>
        </table></div>}
      {data && <p className="text-xs text-[#525B58]">Latest {data.limit} sessions only · Updated {formatDateTimeIN(data.generated_at)}. Closed state does not establish process termination.</p>}
    </>}
  </section>
}
