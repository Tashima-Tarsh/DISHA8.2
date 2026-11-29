import React, { useState, useEffect } from 'react'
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
} from 'lucide-react'

export interface Android15PhoneViewportProps {
  deviceId?: string
  merchantId?: string
  isOnline?: boolean
  redactScreen?: boolean
  onToggleRedact?: () => void
}

type AppScreen = 'home' | 'playstore' | 'observer' | 'settings' | 'phonepe'

export const Android15PhoneViewport: React.FC<Android15PhoneViewportProps> = ({
  deviceId = 'AgenticMobile0001',
  merchantId = 'merchant-0001',
  isOnline = true,
  redactScreen = false,
  onToggleRedact,
}) => {
  const [currentScreen, setCurrentScreen] = useState<AppScreen>('home')
  const [currentTime, setCurrentTime] = useState('10:42')
  const [showNotification, setShowNotification] = useState(false)
  const [recentNotification, setRecentNotification] = useState({
    title: 'PhonePe Business',
    body: 'Received ₹5,000.00 from Customer via UPI',
    utr: '432190881234',
    time: 'Just now',
  })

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

  const triggerTestPayment = () => {
    setShowNotification(true)
    setTimeout(() => setShowNotification(false), 8000)
  }

  return (
    <div className="flex flex-col items-center">
      {/* Quick Screen Switcher Toolbar */}
      <div className="mb-3 flex flex-wrap items-center justify-center gap-1 p-1 rounded-2xl bg-[#FAF8F4] border border-[#E5E0D5] shadow-xs">
        <button
          type="button"
          onClick={() => setCurrentScreen('home')}
          className={`px-2.5 py-1 rounded-xl text-[11px] font-semibold transition-all ${
            currentScreen === 'home'
              ? 'bg-[#1C2120] text-white shadow-xs'
              : 'text-[#525B58] hover:text-[#1C2120] hover:bg-white'
          }`}
        >
          📱 Home
        </button>
        <button
          type="button"
          onClick={() => setCurrentScreen('playstore')}
          className={`px-2.5 py-1 rounded-xl text-[11px] font-semibold transition-all ${
            currentScreen === 'playstore'
              ? 'bg-[#1C2120] text-white shadow-xs'
              : 'text-[#525B58] hover:text-[#1C2120] hover:bg-white'
          }`}
        >
          🛍️ Play Store
        </button>
        <button
          type="button"
          onClick={() => setCurrentScreen('observer')}
          className={`px-2.5 py-1 rounded-xl text-[11px] font-semibold transition-all ${
            currentScreen === 'observer'
              ? 'bg-[#065F46] text-white shadow-xs'
              : 'text-[#525B58] hover:text-[#1C2120] hover:bg-white'
          }`}
        >
          🛡️ G Shop Observer
        </button>
        <button
          type="button"
          onClick={() => {
            triggerTestPayment()
            setCurrentScreen('phonepe')
          }}
          className={`px-2.5 py-1 rounded-xl text-[11px] font-semibold transition-all ${
            currentScreen === 'phonepe'
              ? 'bg-[#5F259F] text-white shadow-xs'
              : 'text-[#525B58] hover:text-[#1C2120] hover:bg-white'
          }`}
        >
          ⚡ PhonePe
        </button>
        <button
          type="button"
          onClick={() => setCurrentScreen('settings')}
          className={`px-2.5 py-1 rounded-xl text-[11px] font-semibold transition-all ${
            currentScreen === 'settings'
              ? 'bg-[#1C2120] text-white shadow-xs'
              : 'text-[#525B58] hover:text-[#1C2120] hover:bg-white'
          }`}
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
          <div className="relative w-full h-7 px-5 pt-1.5 flex items-center justify-between text-white text-[10px] font-medium tracking-tight z-30 bg-black/30 backdrop-blur-sm">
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

          {/* Toast / Notification Banner (Android 15 Pill) */}
          {showNotification && (
            <div className="absolute top-8 left-2 right-2 z-50 animate-in slide-in-from-top-4 duration-300">
              <div className="p-2.5 rounded-2xl bg-[#1C2422]/95 border border-[#10B981]/40 shadow-xl backdrop-blur-md text-white">
                <div className="flex items-start gap-2">
                  <div className="w-6 h-6 rounded-lg bg-[#5F259F] flex items-center justify-center text-[10px] font-bold text-white shrink-0 mt-0.5">
                    पे
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="font-bold text-[#E5E0D5]">{recentNotification.title}</span>
                      <span className="text-[9px] text-[#A2ABA7]">{recentNotification.time}</span>
                    </div>
                    <div className="text-[11px] font-semibold text-white leading-tight mt-0.5 truncate">
                      {recentNotification.body}
                    </div>
                    <div className="text-[9px] text-[#10B981] font-mono mt-1 flex items-center gap-1">
                      <CheckCircle2 className="w-2.5 h-2.5" />
                      Captured by DISHA UpiPaymentObserver · UTR: {recentNotification.utr}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* SCREEN CONTENT AREA */}
          <div className="relative flex-1 w-full overflow-hidden flex flex-col">
            {redactScreen ? (
              /* Security Redaction Shield */
              <div className="flex-1 flex flex-col items-center justify-center p-6 text-center bg-gradient-to-b from-[#111615] to-[#0A0D0C]">
                <div className="w-14 h-14 rounded-2xl bg-[#10B981]/10 border border-[#10B981]/30 flex items-center justify-center mb-3">
                  <ShieldCheck className="w-8 h-8 text-[#10B981]" />
                </div>
                <div className="text-xs font-bold text-white">Security Shield Active</div>
                <p className="text-[10px] text-[#A2ABA7] mt-1.5 leading-relaxed">
                  Display auto-shielded during PIN entry or bank credential verification.
                </p>
                <button
                  type="button"
                  onClick={onToggleRedact}
                  className="mt-4 px-3 py-1 rounded-full text-[10px] font-semibold bg-white/10 hover:bg-white/15 text-[#E5E0D5] border border-white/10 transition-colors"
                >
                  Unmask Display
                </button>
              </div>
            ) : currentScreen === 'home' ? (
              /* 1. Android 15 Home Screen with Google Play Store */
              <div className="flex-1 flex flex-col justify-between p-3.5 bg-gradient-to-b from-[#1C2C27] via-[#101A18] to-[#0B100F] text-white">
                {/* At-a-Glance Widget */}
                <div className="mt-2 space-y-0.5">
                  <div className="text-xs font-semibold text-[#A7F3D0] tracking-wide">
                    {new Date().toLocaleDateString('en-IN', { weekday: 'short', month: 'short', day: 'numeric' })}
                  </div>
                  <div className="text-xl font-bold text-white tracking-tight">26°C · New Delhi</div>
                </div>

                {/* Main App Grid */}
                <div className="grid grid-cols-4 gap-y-4 gap-x-2 my-auto px-1">
                  {/* Google Play Store */}
                  <button
                    type="button"
                    onClick={() => setCurrentScreen('playstore')}
                    className="flex flex-col items-center gap-1 group"
                  >
                    <div className="w-11 h-11 rounded-2xl bg-white shadow-md flex items-center justify-center p-2 group-hover:scale-105 transition-transform">
                      <svg viewBox="0 0 512 512" className="w-full h-full">
                        <path fill="#4285F4" d="M48 38.3L274.5 256 48 473.7c-4.4-4.8-7-11.3-7-18.4V56.7c0-7.1 2.6-13.6 7-18.4z" />
                        <path fill="#FBBC04" d="M352.5 178L82.3 22.4C71.7 16.3 59.3 17.5 48 23.3l226.5 232.7L352.5 178z" />
                        <path fill="#EA4335" d="M48 488.7c11.3 5.8 23.7 7 34.3.9l270.2-155.6-78-78L48 488.7z" />
                        <path fill="#34A853" d="M447.8 233.1l-95.3-55.1-78 78 78 78 95.3-55.1c16.3-9.4 16.3-24.8 0-33.8z" />
                      </svg>
                    </div>
                    <span className="text-[10px] font-medium text-white/90 truncate w-full text-center">Play Store</span>
                  </button>

                  {/* DISHA 8.2 Observer (G Shop) */}
                  <button
                    type="button"
                    onClick={() => setCurrentScreen('observer')}
                    className="flex flex-col items-center gap-1 group relative"
                  >
                    <div className="w-11 h-11 rounded-2xl bg-[#065F46] border border-[#10B981]/50 shadow-md flex items-center justify-center p-2 group-hover:scale-105 transition-transform">
                      <ShieldCheck className="w-6 h-6 text-[#A7F3D0]" />
                    </div>
                    <span className="text-[10px] font-bold text-[#A7F3D0] truncate w-full text-center">G Shop</span>
                    <span className="absolute -top-1 right-2 w-2.5 h-2.5 rounded-full bg-[#10B981] border border-black animate-pulse" />
                  </button>

                  {/* PhonePe */}
                  <button
                    type="button"
                    onClick={() => {
                      triggerTestPayment()
                      setCurrentScreen('phonepe')
                    }}
                    className="flex flex-col items-center gap-1 group"
                  >
                    <div className="w-11 h-11 rounded-2xl bg-[#5F259F] shadow-md flex items-center justify-center text-white font-bold text-base group-hover:scale-105 transition-transform">
                      पे
                    </div>
                    <span className="text-[10px] font-medium text-white/90 truncate w-full text-center">PhonePe</span>
                  </button>

                  {/* Google Pay */}
                  <button
                    type="button"
                    onClick={triggerTestPayment}
                    className="flex flex-col items-center gap-1 group"
                  >
                    <div className="w-11 h-11 rounded-2xl bg-white shadow-md flex items-center justify-center p-2 group-hover:scale-105 transition-transform">
                      <div className="w-6 h-6 rounded-full bg-gradient-to-tr from-[#4285F4] via-[#EA4335] to-[#FBBC04] flex items-center justify-center text-white font-extrabold text-[9px]">
                        G
                      </div>
                    </div>
                    <span className="text-[10px] font-medium text-white/90 truncate w-full text-center">GPay</span>
                  </button>

                  {/* Paytm */}
                  <button
                    type="button"
                    onClick={triggerTestPayment}
                    className="flex flex-col items-center gap-1 group"
                  >
                    <div className="w-11 h-11 rounded-2xl bg-[#002E6E] border border-cyan-400/30 shadow-md flex items-center justify-center text-cyan-300 font-extrabold text-[10px] group-hover:scale-105 transition-transform">
                      Paytm
                    </div>
                    <span className="text-[10px] font-medium text-white/90 truncate w-full text-center">Paytm</span>
                  </button>

                  {/* BHIM UPI */}
                  <button
                    type="button"
                    onClick={triggerTestPayment}
                    className="flex flex-col items-center gap-1 group"
                  >
                    <div className="w-11 h-11 rounded-2xl bg-gradient-to-b from-[#00796B] to-[#004D40] shadow-md flex items-center justify-center text-white font-bold text-[10px] group-hover:scale-105 transition-transform">
                      BHIM
                    </div>
                    <span className="text-[10px] font-medium text-white/90 truncate w-full text-center">BHIM</span>
                  </button>

                  {/* Chrome */}
                  <div className="flex flex-col items-center gap-1 opacity-80">
                    <div className="w-11 h-11 rounded-2xl bg-white shadow-md flex items-center justify-center p-2">
                      <div className="w-6 h-6 rounded-full border-[3px] border-[#4285F4] border-t-[#EA4335] border-r-[#34A853] border-b-[#FBBC04]" />
                    </div>
                    <span className="text-[10px] font-medium text-white/90">Chrome</span>
                  </div>

                  {/* Settings */}
                  <button
                    type="button"
                    onClick={() => setCurrentScreen('settings')}
                    className="flex flex-col items-center gap-1 group"
                  >
                    <div className="w-11 h-11 rounded-2xl bg-[#2C3432] shadow-md flex items-center justify-center p-2 group-hover:scale-105 transition-transform">
                      <Settings className="w-6 h-6 text-[#A2ABA7]" />
                    </div>
                    <span className="text-[10px] font-medium text-white/90 truncate w-full text-center">Settings</span>
                  </button>
                </div>

                {/* Google Search Widget Pill */}
                <div className="w-full py-1.5 px-3 rounded-full bg-white/10 backdrop-blur-md border border-white/15 flex items-center justify-between text-xs text-white/80">
                  <div className="flex items-center gap-2">
                    <span className="font-extrabold text-[#4285F4]">G</span>
                    <span className="text-[10px] text-white/60">Search apps & web...</span>
                  </div>
                  <Search className="w-3 h-3 text-white/60" />
                </div>
              </div>
            ) : currentScreen === 'playstore' ? (
              /* 2. Google Play Store Native View */
              <div className="flex-1 flex flex-col bg-[#121514] text-white overflow-y-auto">
                {/* Play Store Top Bar */}
                <div className="p-3 border-b border-white/10 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <div className="w-5 h-5">
                      <svg viewBox="0 0 512 512" className="w-full h-full">
                        <path fill="#4285F4" d="M48 38.3L274.5 256 48 473.7c-4.4-4.8-7-11.3-7-18.4V56.7c0-7.1 2.6-13.6 7-18.4z" />
                        <path fill="#FBBC04" d="M352.5 178L82.3 22.4C71.7 16.3 59.3 17.5 48 23.3l226.5 232.7L352.5 178z" />
                        <path fill="#EA4335" d="M48 488.7c11.3 5.8 23.7 7 34.3.9l270.2-155.6-78-78L48 488.7z" />
                        <path fill="#34A853" d="M447.8 233.1l-95.3-55.1-78 78 78 78 95.3-55.1c16.3-9.4 16.3-24.8 0-33.8z" />
                      </svg>
                    </div>
                    <span className="text-xs font-bold text-white">Google Play</span>
                  </div>
                  <div className="w-5 h-5 rounded-full bg-[#10B981] text-black font-bold text-[9px] flex items-center justify-center">
                    D
                  </div>
                </div>

                {/* Play Protect Certified Banner */}
                <div className="p-3 bg-[#065F46]/20 border-b border-[#065F46]/40 flex items-center gap-2.5">
                  <ShieldCheck className="w-4 h-4 text-[#10B981] shrink-0" />
                  <div className="text-[10px]">
                    <div className="font-bold text-[#A7F3D0]">Play Protect Certified</div>
                    <div className="text-[#A2ABA7] text-[9px]">Pixel 7 device profile · Android 15 Verified</div>
                  </div>
                </div>

                {/* Installed Payment Apps list */}
                <div className="p-3 space-y-3">
                  <div className="text-[11px] font-bold text-[#A2ABA7] uppercase tracking-wider">
                    Installed on this Virtual Device
                  </div>

                  {/* App Item 1: DISHA Observer */}
                  <div className="p-2.5 rounded-xl bg-white/5 border border-white/10 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <div className="w-8 h-8 rounded-lg bg-[#065F46] flex items-center justify-center">
                        <ShieldCheck className="w-5 h-5 text-[#A7F3D0]" />
                      </div>
                      <div>
                        <div className="text-[11px] font-bold text-white">G Shop Observer</div>
                        <div className="text-[9px] text-[#10B981]">Installed · Background Listener Active</div>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setCurrentScreen('observer')}
                      className="px-2.5 py-1 rounded-lg text-[9px] font-bold bg-[#10B981] text-black"
                    >
                      Open
                    </button>
                  </div>

                  {/* App Item 2: PhonePe */}
                  <div className="p-2.5 rounded-xl bg-white/5 border border-white/10 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <div className="w-8 h-8 rounded-lg bg-[#5F259F] flex items-center justify-center text-white font-bold text-xs">
                        पे
                      </div>
                      <div>
                        <div className="text-[11px] font-bold text-white">PhonePe for Business</div>
                        <div className="text-[9px] text-[#A2ABA7]">Installed (ARM64 via NDK)</div>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setCurrentScreen('phonepe')}
                      className="px-2.5 py-1 rounded-lg text-[9px] font-bold bg-white/10 text-white"
                    >
                      Open
                    </button>
                  </div>

                  {/* App Item 3: Google Play Services */}
                  <div className="p-2.5 rounded-xl bg-white/5 border border-white/10 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <div className="w-8 h-8 rounded-lg bg-[#4285F4] flex items-center justify-center text-white font-extrabold text-[10px]">
                        G
                      </div>
                      <div>
                        <div className="text-[11px] font-bold text-white">Google Play Services</div>
                        <div className="text-[9px] text-[#A2ABA7]">v24.45 (Up to date)</div>
                      </div>
                    </div>
                    <span className="text-[9px] text-[#10B981] font-semibold">Active</span>
                  </div>
                </div>
              </div>
            ) : currentScreen === 'observer' ? (
              /* 3. G Shop Observer APK Native View */
              <div className="flex-1 flex flex-col bg-[#0A0D0C] text-white p-3 space-y-3 overflow-y-auto">
                <div className="flex items-center justify-between border-b border-white/10 pb-2">
                  <div className="flex items-center gap-1.5">
                    <ShieldCheck className="w-4 h-4 text-[#10B981]" />
                    <span className="text-xs font-bold">G Shop Payment Observer</span>
                  </div>
                  <span className="px-2 py-0.5 rounded bg-[#10B981]/20 text-[#10B981] font-mono text-[9px] font-bold">
                    ONLINE
                  </span>
                </div>

                <div className="p-2.5 rounded-xl bg-white/5 border border-white/10 space-y-1.5 text-[10px]">
                  <div className="flex justify-between text-[#A2ABA7]">
                    <span>Target Device:</span>
                    <span className="font-mono text-white">{deviceId}</span>
                  </div>
                  <div className="flex justify-between text-[#A2ABA7]">
                    <span>Android Version:</span>
                    <span className="font-mono text-white">Android 15 (API 35)</span>
                  </div>
                  <div className="flex justify-between text-[#A2ABA7]">
                    <span>Notification Listener:</span>
                    <span className="text-[#10B981] font-bold">ACTIVE & GRANTED</span>
                  </div>
                  <div className="flex justify-between text-[#A2ABA7]">
                    <span>Worker Foreground Service:</span>
                    <span className="text-[#10B981] font-bold">RUNNING</span>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <div className="text-[10px] font-bold text-[#A2ABA7] uppercase tracking-wider">
                    Monitored UPI Apps (11 Hooks Active)
                  </div>
                  <div className="grid grid-cols-2 gap-1.5 text-[9px] font-mono">
                    {[
                      'PhonePe',
                      'Google Pay',
                      'Paytm',
                      'BHIM NPCI',
                      'Cred UPI',
                      'Amazon Pay',
                      'HDFC Mobile',
                      'ICICI iMobile',
                      'SBI Yono',
                      'Axis Mobile',
                      'Kotak 811',
                    ].map((app) => (
                      <div key={app} className="p-1.5 rounded-lg bg-white/5 border border-white/5 flex items-center gap-1 text-[#E5E0D5]">
                        <CheckCircle2 className="w-2.5 h-2.5 text-[#10B981]" />
                        <span className="truncate">{app}</span>
                      </div>
                    ))}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={triggerTestPayment}
                  className="w-full py-2 rounded-xl text-[10px] font-bold bg-[#065F46] hover:bg-[#08785C] text-white flex items-center justify-center gap-1.5 transition-colors"
                >
                  <Sparkles className="w-3 h-3" />
                  Simulate Incoming UPI Payment (₹5,000)
                </button>
              </div>
            ) : currentScreen === 'phonepe' ? (
              /* 4. PhonePe App Mock */
              <div className="flex-1 flex flex-col bg-[#5F259F] text-white p-3 space-y-3 justify-between">
                <div>
                  <div className="flex items-center justify-between border-b border-white/20 pb-2">
                    <span className="text-xs font-bold">PhonePe Business</span>
                    <span className="text-[9px] bg-white/20 px-2 py-0.5 rounded">Verified Merchant</span>
                  </div>
                  <div className="mt-4 p-3 rounded-2xl bg-white/10 backdrop-blur-md text-center">
                    <div className="text-[10px] text-white/80">Today's Collections</div>
                    <div className="text-xl font-bold mt-1">₹45,000.00</div>
                    <div className="text-[9px] text-[#A7F3D0] mt-1">9 Transactions Verified</div>
                  </div>
                </div>
                <div className="p-2 rounded-xl bg-black/20 text-[9px] text-center text-white/80 font-mono">
                  Incoming notifications auto-intercepted by DISHA Observer
                </div>
              </div>
            ) : (
              /* Settings View */
              <div className="flex-1 flex flex-col bg-[#121514] text-white p-3 space-y-2 overflow-y-auto">
                <div className="text-xs font-bold border-b border-white/10 pb-2">Android 15 Settings</div>
                <div className="text-[10px] text-[#A2ABA7] space-y-2">
                  <div className="p-2 rounded-lg bg-white/5">
                    <div className="text-white font-semibold">About emulated device</div>
                    <div>Pixel 7 (panther) · Android 15 VanillaIceCream</div>
                  </div>
                  <div className="p-2 rounded-lg bg-white/5">
                    <div className="text-white font-semibold">Google Play System Update</div>
                    <div>August 2026 Security Patch</div>
                  </div>
                  <div className="p-2 rounded-lg bg-white/5">
                    <div className="text-white font-semibold">Native Bridge Architecture</div>
                    <div>x86_64 with ChromeOS libndk_translation (arm64-v8a enabled)</div>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Android 15 Three-Button Navigation Bar */}
          <div className="relative w-full h-8 px-8 bg-black/60 backdrop-blur-md border-t border-white/5 flex items-center justify-around z-30">
            <button
              type="button"
              title="Back"
              onClick={() => setCurrentScreen('home')}
              className="text-white/70 hover:text-white transition-colors p-1"
            >
              <ChevronLeft className="w-4 h-4 font-bold" />
            </button>
            <button
              type="button"
              title="Home"
              onClick={() => setCurrentScreen('home')}
              className="p-1 text-white/70 hover:text-white transition-colors"
            >
              <Circle className="w-3.5 h-3.5 fill-current" />
            </button>
            <button
              type="button"
              title="Recent Apps"
              onClick={() => setCurrentScreen(currentScreen === 'home' ? 'observer' : 'home')}
              className="p-1 text-white/70 hover:text-white transition-colors"
            >
              <Square className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Viewport Control Badges & Actions */}
      <div className="mt-3 flex items-center gap-2 text-[11px]">
        <button
          type="button"
          onClick={triggerTestPayment}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl font-bold bg-[#065F46] hover:bg-[#08785C] text-white shadow-sm transition-all"
        >
          <Sparkles className="w-3.5 h-3.5 text-[#A7F3D0]" />
          Trigger ₹5,000 Payment
        </button>
        <button
          type="button"
          onClick={() => setCurrentScreen('playstore')}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl font-semibold bg-[#FAF8F4] border border-[#E5E0D5] text-[#1C2120] hover:bg-[#F2EFE9] transition-all"
        >
          <Play className="w-3 h-3 text-[#4285F4] fill-current" />
          Open Play Store
        </button>
      </div>
    </div>
  )
}
