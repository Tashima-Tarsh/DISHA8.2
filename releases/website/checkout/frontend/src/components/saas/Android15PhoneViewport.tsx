import React, { useState, useEffect, useRef } from 'react'
import {
  ShieldCheck,
  Smartphone,
  Search,
  Wifi,
  Battery,
  Settings,
  Bell,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
  ChevronLeft,
  Circle,
  Square,
  Play,
  RotateCw,
  Sparkles,
  Send,
  Video,
  Eye,
  Layers,
} from 'lucide-react'
import { API_ORIGIN } from '../../lib/api'

export interface Android15PhoneViewportProps {
  deviceId?: string
  merchantId?: string
  isOnline?: boolean
  redactScreen?: boolean
  onToggleRedact?: () => void
}

type AppScreen = 'home' | 'playstore' | 'observer' | 'settings' | 'phonepe'
type ViewportMode = 'live_stream' | 'simulator'

export const Android15PhoneViewport: React.FC<Android15PhoneViewportProps> = ({
  deviceId = 'AgenticMobile0001',
  merchantId = 'merchant-0001',
  isOnline = true,
  redactScreen = false,
  onToggleRedact,
}) => {
  const [mode, setMode] = useState<ViewportMode>('live_stream')
  const [currentScreen, setCurrentScreen] = useState<AppScreen>('observer')
  const [currentTime, setCurrentTime] = useState('10:42')
  const [showNotification, setShowNotification] = useState(false)
  const [recentNotification, setRecentNotification] = useState({
    title: 'PhonePe Business',
    body: 'Received ₹5,000.00 from Customer via UPI',
    utr: '432190881234',
    time: 'Just now',
  })

  // Live stream & interactive device state
  const [streamUrl, setStreamUrl] = useState<string>('')
  const [isAdbConnected, setIsAdbConnected] = useState<boolean>(true)
  const [screenTimestamp, setScreenTimestamp] = useState<number>(Date.now())
  const [inputText, setInputText] = useState<string>('')
  const [activeApp, setActiveApp] = useState<string>('com.agentic.pay')
  const [actionFeedback, setActionFeedback] = useState<string | null>(null)
  const screenRef = useRef<HTMLDivElement>(null)

  // Clock tick
  useEffect(() => {
    const update = () => {
      const d = new Date()
      setCurrentTime(d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false }))
    }
    update()
    const timer = setInterval(update, 10000)
    return () => clearInterval(timer)
  }, [])

  // Poll stream status & refresh live frame when in live_stream mode
  useEffect(() => {
    let isMounted = true
    const checkStatus = async () => {
      try {
        const res = await fetch(`${API_ORIGIN}/api/android/stream-status`)
        if (res.ok) {
          const data = await res.json()
          if (isMounted) {
            setStreamUrl(data.stream_url || '')
            setIsAdbConnected(Boolean(data.connected))
          }
        }
      } catch (e) {
        // Fallback
      }
    }
    checkStatus()

    const screenTimer = setInterval(() => {
      if (mode === 'live_stream') {
        setScreenTimestamp(Date.now())
      }
    }, 2000)

    return () => {
      isMounted = false
      clearInterval(screenTimer)
    }
  }, [mode])

  const showFeedback = (msg: string) => {
    setActionFeedback(msg)
    setTimeout(() => setActionFeedback(null), 3000)
  }

  // Handle interactive touch click on screen
  const handleScreenClick = async (e: React.MouseEvent<HTMLDivElement>) => {
    if (mode !== 'live_stream' || !screenRef.current) return
    const rect = screenRef.current.getBoundingClientRect()
    const clickX = e.clientX - rect.left
    const clickY = e.clientY - rect.top
    const androidX = Math.round((clickX / rect.width) * 1080)
    const androidY = Math.round((clickY / rect.height) * 2400)

    try {
      showFeedback(`Tapped (${androidX}, ${androidY})`)
      await fetch(`${API_ORIGIN}/api/android/tap`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ x: androidX, y: androidY }),
      })
      setTimeout(() => setScreenTimestamp(Date.now()), 300)
    } catch (err) {
      console.error('Tap failed:', err)
    }
  }

  // Send Android hardware navigation key (4=BACK, 3=HOME, 187=RECENTS)
  const handleKeyevent = async (keycode: number, label: string) => {
    showFeedback(`Key: ${label}`)
    try {
      await fetch(`${API_ORIGIN}/api/android/key`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ keycode }),
      })
      setTimeout(() => setScreenTimestamp(Date.now()), 400)
    } catch (err) {
      console.error('Keyevent error:', err)
    }
  }

  // Send text to active Android input
  const handleSendText = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!inputText.trim()) return
    const textToSend = inputText
    setInputText('')
    showFeedback(`Typed: "${textToSend}"`)
    try {
      await fetch(`${API_ORIGIN}/api/android/text`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: textToSend }),
      })
      setTimeout(() => setScreenTimestamp(Date.now()), 400)
    } catch (err) {
      console.error('Send text error:', err)
    }
  }

  // Launch App on real Android device
  const handleLaunchApp = async (pkg: string, name: string) => {
    setActiveApp(pkg)
    showFeedback(`Launching ${name}…`)
    try {
      await fetch(`${API_ORIGIN}/api/android/launch-app`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ package: pkg }),
      })
      setTimeout(() => setScreenTimestamp(Date.now()), 600)
    } catch (err) {
      console.error('Launch app error:', err)
    }
  }

  const triggerTestPayment = () => {
    setShowNotification(true)
    setTimeout(() => setShowNotification(false), 8000)
  }

  return (
    <div className="flex flex-col items-center w-full max-w-sm">
      {/* Mode Switcher: Live Video Stream vs Simulator */}
      <div className="mb-3 flex items-center gap-1.5 p-1 rounded-2xl bg-[#FAF8F4] border border-[#E5E0D5] shadow-xs">
        <button
          type="button"
          onClick={() => setMode('live_stream')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
            mode === 'live_stream'
              ? 'bg-[#065F46] text-white shadow-xs'
              : 'text-[#525B58] hover:text-[#1C2120] hover:bg-white'
          }`}
        >
          <Video className="w-3.5 h-3.5 text-[#10B981] animate-pulse" />
          Live Cloud Stream
        </button>
        <button
          type="button"
          onClick={() => setMode('simulator')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
            mode === 'simulator'
              ? 'bg-[#1C2120] text-white shadow-xs'
              : 'text-[#525B58] hover:text-[#1C2120] hover:bg-white'
          }`}
        >
          <Layers className="w-3.5 h-3.5 text-[#E5E0D5]" />
          Observer Mock
        </button>
      </div>

      {/* App Shortcuts Bar */}
      <div className="mb-3 flex flex-wrap items-center justify-center gap-1 p-1 rounded-2xl bg-[#FAF8F4] border border-[#E5E0D5] shadow-xs text-[11px]">
        <button
          type="button"
          onClick={() => {
            if (mode === 'live_stream') handleLaunchApp('com.agentic.pay', 'G Shop Observer')
            else setCurrentScreen('observer')
          }}
          className="px-2 py-1 rounded-xl font-semibold bg-[#065F46] text-white shadow-xs"
        >
          🛡️ G Shop
        </button>
        <button
          type="button"
          onClick={() => {
            if (mode === 'live_stream') handleLaunchApp('com.phonepe.app', 'PhonePe')
            else setCurrentScreen('phonepe')
          }}
          className="px-2 py-1 rounded-xl font-semibold text-[#525B58] hover:bg-white hover:text-[#1C2120]"
        >
          ⚡ PhonePe
        </button>
        <button
          type="button"
          onClick={() => {
            if (mode === 'live_stream') handleLaunchApp('com.google.android.apps.nbu.paisa.user', 'Google Pay')
            else setCurrentScreen('home')
          }}
          className="px-2 py-1 rounded-xl font-semibold text-[#525B58] hover:bg-white hover:text-[#1C2120]"
        >
          🌐 GPay
        </button>
        <button
          type="button"
          onClick={() => {
            if (mode === 'live_stream') handleLaunchApp('net.one97.paytm', 'Paytm')
            else setCurrentScreen('home')
          }}
          className="px-2 py-1 rounded-xl font-semibold text-[#525B58] hover:bg-white hover:text-[#1C2120]"
        >
          💳 Paytm
        </button>
        <button
          type="button"
          onClick={() => {
            if (mode === 'live_stream') handleLaunchApp('com.android.vending', 'Play Store')
            else setCurrentScreen('playstore')
          }}
          className="px-2 py-1 rounded-xl font-semibold text-[#525B58] hover:bg-white hover:text-[#1C2120]"
        >
          🛍️ Play Store
        </button>
        <button
          type="button"
          onClick={() => {
            if (mode === 'live_stream') handleLaunchApp('com.android.settings', 'Settings')
            else setCurrentScreen('settings')
          }}
          className="px-2 py-1 rounded-xl font-semibold text-[#525B58] hover:bg-white hover:text-[#1C2120]"
        >
          ⚙️ Settings
        </button>
      </div>

      {/* Outer Phone Shell (Pixel 7 Obsidian styling) */}
      <div className="relative w-[300px] h-[610px] rounded-[48px] p-3.5 bg-gradient-to-b from-[#2A2E2D] via-[#1C201F] to-[#121514] border-[5px] border-[#2E3332] shadow-2xl overflow-hidden select-none">
        {/* Subtle bezel reflection */}
        <div className="absolute inset-0 rounded-[42px] pointer-events-none border border-white/10" />

        {/* Volume & Power Button Knobs on left/right edges */}
        <div className="absolute -left-1.5 top-28 w-1 h-10 bg-[#3A3F3E] rounded-l-sm" />
        <div className="absolute -left-1.5 top-42 w-1 h-14 bg-[#3A3F3E] rounded-l-sm" />
        <div className="absolute -right-1.5 top-32 w-1 h-12 bg-[#3A3F3E] rounded-r-sm" />

        {/* Inner Phone Screen Canvas */}
        <div className="relative w-full h-full rounded-[38px] bg-[#0E1211] overflow-hidden flex flex-col justify-between border border-black/40">
          {/* Top Speaker & Punch-hole Camera */}
          <div className="absolute top-2 left-0 right-0 flex items-center justify-center z-40 pointer-events-none">
            <div className="w-3.5 h-3.5 rounded-full bg-black border border-white/15 flex items-center justify-center">
              <div className="w-1.5 h-1.5 rounded-full bg-[#182322]" />
            </div>
          </div>

          {/* Android 15 Status Bar */}
          <div className="relative w-full h-7 px-5 pt-1.5 flex items-center justify-between text-white text-[10px] font-medium tracking-tight z-30 bg-black/40 backdrop-blur-sm">
            <div className="font-semibold text-[11px]">{currentTime}</div>
            <div className="flex items-center gap-1.5 opacity-90 text-[10px]">
              <span className="text-[9px] font-bold tracking-tighter">5G</span>
              <Wifi className="w-3 h-3" />
              <div className="flex items-center gap-0.5">
                <span>98%</span>
                <Battery className="w-3 h-3 fill-current" />
              </div>
            </div>
          </div>

          {/* Live Action Toast Banner */}
          {actionFeedback && (
            <div className="absolute top-8 left-3 right-3 z-50 p-2 rounded-xl bg-[#065F46]/95 border border-[#10B981] text-white text-[10px] font-bold text-center shadow-lg animate-bounce">
              {actionFeedback}
            </div>
          )}

          {/* Screen Content Viewport */}
          <div
            ref={screenRef}
            onClick={handleScreenClick}
            className="relative flex-1 w-full overflow-hidden flex flex-col cursor-pointer"
          >
            {mode === 'live_stream' ? (
              /* REAL LIVE VIDEO / ADB SCREEN STREAM */
              <div className="relative flex-1 w-full h-full bg-black flex flex-col items-center justify-center overflow-hidden">
                <img
                  key={screenTimestamp}
                  src={`${API_ORIGIN}/api/android/live-screen?t=${screenTimestamp}`}
                  alt="Live Cloud Android Screen"
                  className="w-full h-full object-contain pointer-events-auto"
                  onError={(e) => {
                    // Fallback to active app view when no screenshot frame
                    ;(e.target as HTMLElement).style.display = 'none'
                  }}
                  onLoad={(e) => {
                    ;(e.target as HTMLElement).style.display = 'block'
                  }}
                />

                {/* Live Stream Overlay Details */}
                <div className="absolute bottom-2 left-2 right-2 p-2 rounded-xl bg-black/80 backdrop-blur-md border border-white/10 text-white text-[9px] pointer-events-none flex items-center justify-between">
                  <div className="flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-[#10B981] animate-ping" />
                    <span className="font-bold text-[#A7F3D0]">LIVE ADB STREAM</span>
                  </div>
                  <span className="text-[#A2ABA7] font-mono">1080×2400 · 60Hz</span>
                </div>
              </div>
            ) : (
              /* SIMULATOR MOCK MODE */
              currentScreen === 'observer' ? (
                <div className="flex-1 flex flex-col justify-between p-3.5 bg-gradient-to-b from-[#0E1513] via-[#09100E] to-[#040807] text-white">
                  <div className="flex items-center justify-between pb-2 border-b border-white/10">
                    <div className="flex items-center gap-1.5">
                      <ShieldCheck className="w-4 h-4 text-[#10B981]" />
                      <span className="font-bold text-xs text-white">G Shop Payment Observer</span>
                    </div>
                    <span className="px-1.5 py-0.5 rounded text-[8px] font-bold bg-[#10B981]/20 text-[#10B981]">
                      ONLINE
                    </span>
                  </div>
                  <div className="p-3 rounded-2xl bg-white/5 border border-white/10 space-y-2 text-[10px]">
                    <div className="flex justify-between">
                      <span className="text-[#A2ABA7]">Target Device:</span>
                      <span className="font-mono text-white font-bold">{deviceId}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[#A2ABA7]">Android Version:</span>
                      <span className="text-[#A7F3D0] font-bold">Android 15 (API 35)</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[#A2ABA7]">Notification Listener:</span>
                      <span className="text-[#10B981] font-bold">ACTIVE & GRANTED</span>
                    </div>
                  </div>
                  <div className="space-y-1.5">
                    <div className="text-[10px] font-bold text-[#A2ABA7] uppercase tracking-wider">
                      Monitored UPI Apps (11 Hooks)
                    </div>
                    <div className="grid grid-cols-2 gap-1 text-[9px]">
                      {['PhonePe', 'Google Pay', 'Paytm', 'BHIM NPCI', 'Cred UPI', 'Amazon Pay'].map((app) => (
                        <div key={app} className="p-1.5 rounded-lg bg-white/5 border border-white/5 flex items-center gap-1 text-white">
                          <CheckCircle2 className="w-3 h-3 text-[#10B981]" />
                          <span>{app}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={triggerTestPayment}
                    className="w-full py-2 rounded-xl bg-[#065F46] hover:bg-[#08785C] text-white text-[11px] font-bold shadow-md flex items-center justify-center gap-1.5 transition-all"
                  >
                    <Sparkles className="w-3.5 h-3.5 text-[#A7F3D0]" />
                    Simulate Incoming UPI Payment (₹5,000)
                  </button>
                </div>
              ) : (
                <div className="flex-1 flex flex-col justify-between p-3.5 bg-gradient-to-b from-[#1C2C27] via-[#101A18] to-[#0B100F] text-white">
                  <div className="text-center py-6 space-y-2">
                    <Smartphone className="w-10 h-10 text-[#A7F3D0] mx-auto opacity-70" />
                    <div className="text-xs font-bold">{currentScreen.toUpperCase()} SCREEN</div>
                    <p className="text-[10px] text-[#A2ABA7]">Interactive view ready in Live Cloud Stream mode.</p>
                  </div>
                </div>
              )
            )}
          </div>

          {/* Android 15 Three-Button Navigation Bar (Real ADB Key Events) */}
          <div className="relative w-full h-8 px-8 bg-black/80 backdrop-blur-md border-t border-white/5 flex items-center justify-around z-30">
            <button
              type="button"
              title="Back (KeyCode 4)"
              onClick={() => handleKeyevent(4, 'BACK')}
              className="text-white/70 hover:text-white transition-colors p-1"
            >
              <ChevronLeft className="w-4 h-4 font-bold" />
            </button>
            <button
              type="button"
              title="Home (KeyCode 3)"
              onClick={() => handleKeyevent(3, 'HOME')}
              className="p-1 text-white/70 hover:text-white transition-colors"
            >
              <Circle className="w-3.5 h-3.5 fill-current" />
            </button>
            <button
              type="button"
              title="Recent Apps (KeyCode 187)"
              onClick={() => handleKeyevent(187, 'RECENTS')}
              className="p-1 text-white/70 hover:text-white transition-colors"
            >
              <Square className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Typing & Input Bar for Live Device Control */}
      {mode === 'live_stream' && (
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
          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl font-bold bg-[#FAF8F4] border border-[#E5E0D5] text-[#1C2120] hover:bg-[#F2EFE9] shadow-xs transition-all"
        >
          <RotateCw className="w-3 h-3 text-[#525B58]" />
          Refresh Screen
        </button>
        <button
          type="button"
          onClick={() => handleLaunchApp('com.agentic.pay', 'G Shop Observer')}
          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl font-bold bg-[#065F46] hover:bg-[#08785C] text-white shadow-xs transition-all"
        >
          <ShieldCheck className="w-3.5 h-3.5 text-[#A7F3D0]" />
          Observer Foreground
        </button>
      </div>
    </div>
  )
}