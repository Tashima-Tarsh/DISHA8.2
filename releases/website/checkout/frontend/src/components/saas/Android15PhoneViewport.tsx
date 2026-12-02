import React, { useEffect, useState } from 'react'
import { useAuth } from '@clerk/react'
import { Smartphone, RefreshCw } from 'lucide-react'
import { API_ORIGIN, apiRequest } from '../../lib/api'

export interface Android15PhoneViewportProps {
  deviceId?: string
  ownerScope?: boolean
}

export const Android15PhoneViewport: React.FC<Android15PhoneViewportProps> = ({ deviceId, ownerScope = false }) => {
  const { getToken, isSignedIn } = useAuth()
  const [frame, setFrame] = useState<{ url: string; deviceId: string } | null>(null)
  const [state, setState] = useState('Not connected')
  const [refresh, setRefresh] = useState(0)
  useEffect(() => {
    setFrame(null)
    setState(deviceId ? 'Connecting' : 'No phone assigned')
    if (!deviceId || !isSignedIn) return
    let active = true
    let url: string | null = null
    let timer: ReturnType<typeof setTimeout> | undefined
    const controller = new AbortController()
    const path = `${ownerScope ? '/super-admin' : ''}/android/device/${encodeURIComponent(deviceId)}`
    const run = async () => {
      try {
        const status = await apiRequest<{ connected: boolean; state: string }>(`${path}/status`, getToken)
        if (!active) return
        if (!status.connected) throw new Error(status.state === 'Action Required' ? 'Not connected' : 'Phone offline')
        const token = await getToken()
        if (!token) throw new Error('Sign in required')
        const res = await fetch(`${API_ORIGIN}/api${path}/live-screen`, { headers: { Authorization: `Bearer ${token}` }, signal: controller.signal, cache: 'no-store' })
        if (!res.ok || !res.headers.get('content-type')?.startsWith('image/png')) throw new Error('Screen unavailable')
        const blob = await res.blob()
        if (!active) return
        const next = URL.createObjectURL(blob)
        if (url) URL.revokeObjectURL(url)
        url = next
        setFrame({ url: next, deviceId })
        setState('Connected')
      } catch {
        if (active) {
          if (url) URL.revokeObjectURL(url)
          url = null
          setFrame(null)
          setState('Screen unavailable')
        }
      } finally {
        if (active) timer = setTimeout(run, 3000)
      }
    }
    void run()
    return () => { active = false; controller.abort(); if (timer) clearTimeout(timer); if (url) URL.revokeObjectURL(url) }
  }, [deviceId, ownerScope, getToken, isSignedIn, refresh])
  const visible = Boolean(isSignedIn && frame && frame.deviceId === deviceId && state === 'Connected')
  return (
    <div className="flex flex-col items-center w-full max-w-sm mx-auto">
      <div className="mb-3 px-3 py-1 rounded-full border border-[#E5E0D5] text-xs font-semibold">{visible ? 'Connected' : state}</div>
      <div className="relative w-full max-w-[300px] aspect-[300/610] rounded-[48px] p-3.5 bg-gradient-to-b from-[#2A2E2D] via-[#1C201F] to-[#121514] border-[5px] border-[#2E3332] shadow-2xl overflow-hidden">
        <div className="relative h-full w-full rounded-[38px] bg-[#0E1211] overflow-hidden flex items-center justify-center">
          {visible && frame ? <img src={frame.url} alt="Current Android screen" className="w-full h-full object-contain" /> : <div className="text-center p-5 text-white"><Smartphone className="mx-auto w-10 h-10 mb-3 text-[#A7F3D0]" /><p className="text-sm font-semibold">{deviceId ? state : 'No phone assigned'}</p></div>}
        </div>
      </div>
      <button type="button" disabled={!deviceId || !isSignedIn} onClick={() => setRefresh(x => x + 1)} className="mt-3 px-3 py-2 rounded-xl border border-[#E5E0D5] text-xs flex items-center gap-2 disabled:opacity-50"><RefreshCw className="w-3.5 h-3.5" />Refresh screen</button>
      <p className="text-xs text-[#525B58] mt-2">Development phone preview</p>
    </div>
  )
}
