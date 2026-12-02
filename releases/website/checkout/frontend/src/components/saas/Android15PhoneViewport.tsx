import React, { useState, useEffect, useRef } from 'react'
import { useAuth } from '@clerk/react'
import {
  ShieldCheck,
  Smartphone,
  Search,
  Wifi,
  Battery,
  Settings,
  CheckCircle2,
  AlertCircle,
  ChevronLeft,
  Circle,
  Square,
  Play,
  RotateCw,
  Send,
  Video,
  ExternalLink,
} from 'lucide-react'
import { apiRequest, ApiError, API_ORIGIN } from '../../lib/api'

export interface Android15PhoneViewportProps {
  deviceId?: string
  merchantId?: string
  ownerScope?: boolean
  connectionState?: 'Ready' | 'Starting' | 'Online' | 'Offline' | 'Connecting' | 'Restarting' | 'Action Required' | 'Not Assigned'
  redactScreen?: boolean
  onToggleRedact?: () => void
}

type ViewportMode = 'live_stream' | 'offline'

export const Android15PhoneViewport: React.FC<Android15PhoneViewportProps> = ({
  deviceId,
  merchantId,
  ownerScope = false,
  connectionState = 'Not Assigned',
  redactScreen = false,
  onToggleRedact,
}) => {
  const { getToken, isSignedIn } = useAuth()
  const [mode, setMode] = useState<ViewportMode>('offline')
  const [screenTimestamp, setScreenTimestamp] = useState<number>(Date.now())
  const [inputText, setInputText] = useState<string>('')
  const [actionFeedback, setActionFeedback] = useState<string | null>(null)
  const [deviceStatus, setDeviceStatus] = useState<string>('Not Assigned')
  const [deviceConnected, setDeviceConnected] = useState<boolean>(false)
  const screenRef = useRef<HTMLDivElement>(null)
  const [screenUrl, setScreenUrl] = useState<string | null>(null)
  const devicePath = `${ownerScope ? '/super-admin' : ''}/android/device/${encodeURIComponent(deviceId || '')}`

  // Clock
  useEffect(() => {
    const update = () => {
      const d = new Date()
    }
    update()
    const timer = setInterval(update, 10000)
    return () => clearInterval(timer)
  }, [])

  // Poll device status
  useEffect(() => {
    let isMounted = true
    const pollStatus = async () => {
      if (!deviceId || !isSignedIn) return
      try {
        const status = await apiRequest<{ device_id: string; state: string; connected: boolean; last_heartbeat?: number }>(
          `${devicePath}/status`,
          getToken,
        )
        if (isMounted) {
          setDeviceStatus(status.state)
          setDeviceConnected(status.connected)
          if (status.state === 'Online' && mode === 'offline') {
            setMode('live_stream')
          }
          if (status.state !== 'Online' && mode === 'live_stream') {
            setMode('offline')
          }
        }
      } catch {
        if (isMounted) {
          setDeviceConnected(false)
          setMode('offline')
        }
      }
    }
    pollStatus()
    const timer = setInterval(pollStatus, 5000)
    return () => {
      isMounted = false
      clearInterval(timer)
    }
  }, [deviceId, isSignedIn, getToken, mode, ownerScope])

  useEffect(() => {
    let active = true
    let frame: string | null = null
    const controller = new AbortController()
    setScreenUrl(null)
    if (!deviceId || !deviceConnected || redactScreen || !isSignedIn) return () => controller.abort()
    const capture = async () => {
      try {
        const token = await getToken()
        if (!token) throw new Error('Session unavailable')
        const res = await fetch(`${API_ORIGIN}/api${devicePath}/live-screen`, { headers: { Authorization: `Bearer ${token}` }, cache: 'no-store', signal: controller.signal })
        if (!res.ok || !res.headers.get('content-type')?.startsWith('image/png')) throw new Error('Screen unavailable')
        const blob = await res.blob()
        if (!active) return
        const next = URL.createObjectURL(blob)
        if (frame) URL.revokeObjectURL(frame)
        frame = next
        setScreenUrl(next)
      } catch {
        if (active) { if (frame) URL.revokeObjectURL(frame); frame = null; setScreenUrl(null) }
      }
    }
    void capture()
    const timer = setInterval(capture, 2000)
    return () => { active = false; controller.abort(); clearInterval(timer); if (frame) URL.revokeObjectURL(frame) }
  }, [deviceId, deviceConnected, devicePath, isSignedIn, redactScreen, getToken, screenTimestamp])

  const showFeedback = (msg: string) => {
    setActionFeedback(msg)
    setTimeout(() => setActionFeedback(null), 3000)
  }

  const handleScreenClick = async (e: React.MouseEvent<HTMLDivElement>) => {
    if (mode !== 'live_stream' || !screenRef.current || !deviceId || !deviceConnected || redactScreen || !screenUrl) return
    const img = screenRef.current.querySelector('img')
    if (!img?.naturalWidth || !img.naturalHeight) return
    const rect = img.getBoundingClientRect()
    const scale = Math.min(rect.width / img.naturalWidth, rect.height / img.naturalHeight)
    const x = e.clientX - rect.left - (rect.width - img.naturalWidth * scale) / 2
    const y = e.clientY - rect.top - (rect.height - img.naturalHeight * scale) / 2
    if (x < 0 || y < 0 || x >= img.naturalWidth * scale || y >= img.naturalHeight * scale) return
    const androidX = Math.floor(x / scale)
    const androidY = Math.floor(y / scale)

    try {
      await apiRequest(`${devicePath}/tap`, getToken, {
        method: 'POST',
        body: JSON.stringify({ x: androidX, y: androidY }),
      })
      showFeedback("Tap delivered")
      setTimeout(() => setScreenTimestamp(Date.now()), 300)
    } catch (err) {
      console.error('Tap failed:', err)
    }
  }

  const handleKeyevent = async (keycode: number, label: string) => {
    if (!deviceId || !deviceConnected || redactScreen) return
    showFeedback(`Key: ${label}`)
    try {
      await apiRequest(`${devicePath}/key`, getToken, {
        method: 'POST',
        body: JSON.stringify({ keycode }),
      })
      setTimeout(() => setScreenTimestamp(Date.now()), 400)
    } catch (err) {
      console.error('Keyevent error:', err)
    }
  }

  const handleSendText = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!inputText.trim() || !deviceId || !deviceConnected || redactScreen) return
    const textToSend = inputText
    setInputText('')
    try {
      await apiRequest(`${devicePath}/text`, getToken, {
        method: 'POST',
        body: JSON.stringify({ text: textToSend }),
      })
      setTimeout(() => setScreenTimestamp(Date.now()), 400)
    } catch (err) {
      console.error('Send text error:', err)
    }
  }

  const handleLaunchApp = async (pkg: string, name: string) => {
    if (!deviceId || !deviceConnected || redactScreen) return
    showFeedback(`Launching ${name}…`)
    try {
      await apiRequest(`${devicePath}/launch-app`, getToken, {
        method: 'POST',
        body: JSON.stringify({ package: pkg }),
      })
      setTimeout(() => setScreenTimestamp(Date.now()), 600)
    } catch (err) {
      console.error('Launch app error:', err)
    }
  }

  const getStatusVariant = (state: string) => {
    switch (state) {
      case 'Online': return 'bg-[#ECFDF5] text-[#065F46] border border-[#065F46]/20'
      case 'Starting': return 'bg-[#FEF3C7] text-[#B45309] border border-[#B45309]/20'
      case 'Restarting': return 'bg-[#FEF3C7] text-[#B45309] border border-[#B45309]/20'
      case 'Offline': return 'bg-[#FEF3C7] text-[#B45309] border border-[#B45309]/20'
      case 'Action Required': return 'bg-[#FEF2F2] text-[#BE123C] border border-[#BE123C]/20'
      case 'Not Assigned': return 'bg-[#FAF8F4] text-[#525B58] border border-[#E5E0D5]'
      default: return 'bg-[#FAF8F4] text-[#525B58] border border-[#E5E0D5]'
    }
  }

  const getStatusDot = (state: string) => {
    switch (state) {
      case 'Online': return 'bg-[#10B981] animate-pulse'
      case 'Offline': return 'bg-[#F59E0B]'
      case 'Action Required': return 'bg-[#BE123C]'
      default: return 'bg-[#94A3B8]'
    }
  }

  return (
    <div className="flex flex-col items-center w-full max-w-sm">
      {/* Connection Status Bar */}
      <div className="mb-3 flex items-center gap-1.5 p-1 rounded-2xl bg-[#FAF8F4] border border-[#E5E0D5] shadow-xs">
        <span className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-bold ${getStatusVariant(deviceStatus)}`}>
          <span className={`w-2 h-2 rounded-full ${getStatusDot(deviceStatus)}`} />
          {deviceStatus}
        </span>
      </div>

      {/* App Shortcuts Bar */}
      <div className="mb-3 flex flex-wrap items-center justify-center gap-1 p-1 rounded-2xl bg-[#FAF8F4] border border-[#E5E0D5] shadow-xs text-[11px]">
        <button
          type="button"
          onClick={() => handleLaunchApp('com.android.vending', 'Play Store')}
          disabled={mode !== 'live_stream'}
          className={`px-2 py-1 rounded-xl font-semibold transition-all ${
            mode === 'live_stream'
              ? 'bg-[#065F46] text-white shadow-xs'
              : 'text-[#94A3B8] bg-[#F3EFE6]'
          }`}
        >
          🛍️ Play Store
        </button>
        <button
          type="button"
          onClick={() => handleLaunchApp('com.android.settings', 'Settings')}
          disabled={mode !== 'live_stream'}
          className={`px-2 py-1 rounded-xl font-semibold transition-all ${
            mode === 'live_stream'
              ? 'bg-[#065F46] text-white shadow-xs'
              : 'text-[#94A3B8] bg-[#F3EFE6]'
          }`}
        >
          ⚙️ Settings
        </button>
        <button
          type="button"
          onClick={() => handleLaunchApp('com.android.chrome', 'Chrome')}
          disabled={mode !== 'live_stream'}
          className={`px-2 py-1 rounded-xl font-semibold transition-all ${
            mode === 'live_stream'
              ? 'bg-[#065F46] text-white shadow-xs'
              : 'text-[#94A3B8] bg-[#F3EFE6]'
          }`}
        >
          🌐 Chrome
        </button>
        <button
          type="button"
          onClick={() => handleLaunchApp('com.google.android.gm', 'Gmail')}
          disabled={mode !== 'live_stream'}
          className={`px-2 py-1 rounded-xl font-semibold transition-all ${
            mode === 'live_stream'
              ? 'bg-[#065F46] text-white shadow-xs'
              : 'text-[#94A3B8] bg-[#F3EFE6]'
          }`}
        >
          📧 Gmail
        </button>
      </div>

      {/* Outer Phone Shell */}
      <div className="relative w-[300px] h-[610px] rounded-[48px] p-3.5 bg-gradient-to-b from-[#2A2E2D] via-[#1C201F] to-[#121514] border-[5px] border-[#2E3332] shadow-2xl overflow-hidden select-none">
        <div className="absolute inset-0 rounded-[42px] pointer-events-none border border-white/10" />

        <div className="absolute -left-1.5 top-28 w-1 h-10 bg-[#3A3F3E] rounded-l-sm" />
        <div className="absolute -left-1.5 top-42 w-1 h-14 bg-[#3A3F3E] rounded-l-sm" />
        <div className="absolute -right-1.5 top-32 w-1 h-12 bg-[#3A3F3E] rounded-r-sm" />

        <div className="relative w-full h-full rounded-[38px] bg-[#0E1211] overflow-hidden flex flex-col justify-between border border-black/40">
          <div className="absolute top-2 left-0 right-0 flex items-center justify-center z-40 pointer-events-none">
            <div className="w-3.5 h-3.5 rounded-full bg-black border border-white/15 flex items-center justify-center">
              <div className="w-1.5 h-1.5 rounded-full bg-[#182322]" />
            </div>
          </div>

          <div className="relative w-full h-7 px-5 pt-1.5 flex items-center justify-between text-white text-[10px] font-medium tracking-tight z-30 bg-black/40 backdrop-blur-sm">
            <div className="font-semibold text-[11px]">
              {new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false })}
            </div>
            <div className="flex items-center gap-1.5 opacity-90 text-[10px]">
              <span className="text-[9px]">{deviceConnected ? 'Connected' : 'Not connected'}</span>
            </div>
          </div>

          {actionFeedback && (
            <div className="absolute top-8 left-3 right-3 z-50 p-2 rounded-xl bg-[#065F46]/95 border border-[#10B981] text-white text-[10px] font-bold text-center shadow-lg animate-bounce">
              {actionFeedback}
            </div>
          )}

          <div
            ref={screenRef}
            onClick={handleScreenClick}
            className="relative flex-1 w-full overflow-hidden flex flex-col cursor-pointer"
          >
            {mode === 'live_stream' && deviceConnected && screenUrl && !redactScreen ? (
              <div className="relative flex-1 w-full h-full bg-black flex flex-col items-center justify-center overflow-hidden">
                <img
                  key={screenTimestamp}
                  src={screenUrl}
                  alt="Live Android Screen"
                  className="w-full h-full object-contain pointer-events-auto"
                  onError={(e) => {
                    ;(e.target as HTMLElement).style.display = 'none'
                  }}
                  onLoad={(e) => {
                    ;(e.target as HTMLElement).style.display = 'block'
                  }}
                />
                <div className="absolute bottom-2 left-2 right-2 p-2 rounded-xl bg-black/80 backdrop-blur-md border border-white/10 text-white text-[9px] pointer-events-none flex items-center justify-between">
                  <div className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-[#10B981] animate-ping" />
                    <span className="font-bold text-[#A7F3D0]">LIVE SCREEN</span>
                  </div>
                  <span className="text-[#A2ABA7]">Authenticated capture</span>
                </div>
              </div>
            ) : (
              <div className="flex-1 flex flex-col justify-between p-3.5 bg-gradient-to-b from-[#0E1513] via-[#09100E] to-[#040807] text-white">
                <div className="flex items-center justify-between pb-2 border-b border-white/10">
                  <div className="flex items-center gap-1.5">
                    <ShieldCheck className="w-4 h-4 text-[#10B981]" />
                    <span className="font-bold text-xs text-white">Android Phone</span>
                  </div>
                  <span className={`px-1.5 py-0.5 rounded text-[8px] font-bold ${getStatusDot(deviceStatus)}`}>
                    {deviceStatus === 'Online' ? 'LIVE' : 'OFFLINE'}
                  </span>
                </div>
                <div className="p-3 rounded-2xl bg-white/5 border border-white/10 space-y-2 text-[10px]">
                  <div className="flex justify-between">
                    <span className="text-[#A2ABA7]">Device:</span>
                    <span className="font-mono text-white font-bold">{deviceId}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#A2ABA7]">State:</span>
                    <span className="text-[#A7F3D0] font-bold">{deviceStatus}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#A2ABA7]">Connection:</span>
                    <span className={deviceConnected ? 'text-[#10B981] font-bold' : 'text-[#F59E0B] font-bold'}>
                      {deviceConnected ? 'Connected' : 'Disconnected'}
                    </span>
                  </div>
                </div>
                <div className="space-y-1.5">
                  {deviceStatus === 'Not Assigned' && (
                    <div className="text-center py-6">
                      <Smartphone className="w-10 h-10 text-[#A7F3D0] mx-auto opacity-70" />
                      <div className="text-xs font-bold text-[#A7F3D0]">No Phone Assigned</div>
                      <p className="text-[10px] text-[#A2ABA7] mt-1">Request a device from Super Admin to get started.</p>
                    </div>
                  )}
                  {deviceStatus === 'Offline' && (
                    <div className="text-center py-6">
                      <Smartphone className="w-10 h-10 text-[#F59E0B] mx-auto opacity-70" />
                      <div className="text-xs font-bold text-[#F59E0B]">Phone Offline</div>
                      <p className="text-[10px] text-[#A2ABA7] mt-1">Start the phone from the workspace to begin.</p>
                    </div>
                  )}
                  {deviceStatus === 'Starting' || deviceStatus === 'Restarting' && (
                    <div className="text-center py-6">
                      <Smartphone className="w-10 h-10 text-[#B45309] mx-auto opacity-70 animate-pulse" />
                      <div className="text-xs font-bold text-[#B45309]">{deviceStatus}</div>
                      <p className="text-[10px] text-[#A2ABA7] mt-1">Please wait while the phone boots.</p>
                    </div>
                  )}
                  {!deviceConnected && deviceStatus !== 'Not Assigned' && deviceStatus !== 'Offline' && deviceStatus !== 'Starting' && deviceStatus !== 'Restarting' && (
                    <div className="text-center py-6">
                      <Smartphone className="w-10 h-10 text-[#94A3B8] mx-auto opacity-70" />
                      <div className="text-xs font-bold text-[#94A3B8]">Screen Unavailable</div>
                      <p className="text-[10px] text-[#A2ABA7] mt-1">Unable to connect to the device screen.</p>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>

          <div className="relative w-full h-8 px-8 bg-black/80 backdrop-blur-md border-t border-white/5 flex items-center justify-around z-30">
            <button
              type="button"
              title="Back (KeyCode 4)"
              disabled={mode !== 'live_stream'}
              onClick={() => handleKeyevent(4, 'BACK')}
              className={`text-white/70 hover:text-white transition-colors p-1 ${mode !== 'live_stream' ? 'opacity-50 cursor-not-allowed' : ''}`}
            >
              <ChevronLeft className="w-4 h-4 font-bold" />
            </button>
            <button
              type="button"
              title="Home (KeyCode 3)"
              disabled={mode !== 'live_stream'}
              onClick={() => handleKeyevent(3, 'HOME')}
              className={`p-1 text-white/70 hover:text-white transition-colors ${mode !== 'live_stream' ? 'opacity-50 cursor-not-allowed' : ''}`}
            >
              <Circle className="w-3.5 h-3.5 fill-current" />
            </button>
            <button
              type="button"
              title="Recent Apps (KeyCode 187)"
              disabled={mode !== 'live_stream'}
              onClick={() => handleKeyevent(187, 'RECENTS')}
              className={`p-1 text-white/70 hover:text-white transition-colors ${mode !== 'live_stream' ? 'opacity-50 cursor-not-allowed' : ''}`}
            >
              <Square className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Typing & Input Bar */}
      {mode === 'live_stream' && deviceConnected && (
        <form onSubmit={handleSendText} className="mt-3 w-full flex items-center gap-1.5">
          <input
            type="text"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            placeholder="Type text or PIN to device…"
            className="flex-1 px-3 py-1.5 rounded-xl border border-[#E5E0D5] bg-white text-xs text-[#1C2120] placeholder-[#A2ABA7] focus:outline-none focus:ring-1 focus:ring-[#065F46]"
          />
          <button
            type="submit"
            className="px-3 py-1.5 rounded-xl bg-[#1C2120] hover:bg-[#2A2E2D] text-white text-xs font-bold shadow-xs flex items-center gap-1"
          >
            <Send className="w-3 h-3" />
            Send
          </button>
        </form>
      )}

      {/* Viewport Action Badges */}
      <div className="mt-2.5 flex items-center gap-2 text-[11px]">
        <button
          type="button"
          onClick={() => setScreenTimestamp(Date.now())}
          disabled={mode !== 'live_stream'}
          className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-xl font-bold transition-all ${
            mode === 'live_stream'
              ? 'bg-[#FAF8F4] border border-[#E5E0D5] text-[#1C2120] hover:bg-[#F2EFE9] shadow-xs'
              : 'text-[#94A3B8] bg-[#F3EFE6] border border-transparent'
          }`}
        >
          <RotateCw className="w-3 h-3 text-[#525B58]" />
          Refresh Screen
        </button>
        <button
          type="button"
          onClick={() => handleLaunchApp('com.android.settings', 'Settings')}
          disabled={mode !== 'live_stream'}
          className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-xl font-bold transition-all ${
            mode === 'live_stream'
              ? 'bg-[#065F46] hover:bg-[#08785C] text-white shadow-xs'
              : 'text-[#94A3B8] bg-[#F3EFE6] border border-transparent'
          }`}
        >
          <ShieldCheck className="w-3.5 h-3.5 text-[#A7F3D0]" />
          Settings
        </button>
      </div>
    </div>
  )
}
