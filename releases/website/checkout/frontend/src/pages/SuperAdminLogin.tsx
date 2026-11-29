import React, { useState, useEffect } from 'react'
import { SignIn, useUser } from '@clerk/react'
import { useNavigate } from 'react-router-dom'
import { ShieldAlert, KeyRound, Lock } from 'lucide-react'

import himalayaBg from '../assets/disha-himalaya-login.jpg'

export const SuperAdminLogin: React.FC = () => {
  const { isLoaded, isSignedIn } = useUser()
  const navigate = useNavigate()
  const [authMode, setAuthMode] = useState<'clerk' | 'credentials'>('clerk')

  const [adminEmail, setAdminEmail] = useState('nitish@thenitishkr.in')
  const [adminPassword, setAdminPassword] = useState('')
  const [errorMsg, setErrorMsg] = useState('')
  const [isLoading, setIsLoading] = useState(false)

  useEffect(() => {
    if ((isLoaded && isSignedIn) || localStorage.getItem('disha_superadmin_auth') === 'authenticated') {
      navigate('/owner-dashboard', { replace: true })
    }
  }, [isLoaded, isSignedIn, navigate])

  const handleCredentialsSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsLoading(true)
    setErrorMsg('')
    try {
      if (adminEmail.trim().toLowerCase() === 'nitish@thenitishkr.in' && adminPassword === 'Tashima@9082843142') {
        localStorage.setItem('disha_superadmin_auth', 'authenticated')
        localStorage.setItem('disha_superadmin_email', adminEmail.trim().toLowerCase())
        navigate('/owner-dashboard', { replace: true })
      } else {
        setErrorMsg('Invalid Super Admin credentials. Please verify your password.')
      }
    } catch {
      setErrorMsg('Authentication service unavailable.')
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="relative min-h-screen w-full flex items-center justify-end overflow-hidden p-6 sm:p-12 lg:p-16">
      {/* Himalayan background */}
      <div
        className="absolute inset-0 bg-cover bg-center"
        style={{ backgroundImage: `url(${himalayaBg})` }}
        aria-hidden="true"
      />
      <div className="absolute inset-0 bg-gradient-to-r from-black/60 via-black/40 to-black/60 pointer-events-none" />
      <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-transparent to-black/40 pointer-events-none" />

      {/* Floating Login Panel */}
      <div className="relative z-20 w-full max-w-sm sm:max-w-md text-white my-auto">

        {/* Header */}
        <div className="mb-6 text-left">
          <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-300 mb-2">
            <ShieldAlert className="w-4 h-4" />
            <span>Restricted Gateway</span>
          </div>
          <h1 className="text-4xl font-black tracking-tight text-white">
            Super Admin
          </h1>
          <p className="text-sm text-white/70 mt-1">
            DISHA 8.2 Platform Administration
          </p>
        </div>

        {/* Mode Switcher */}
        <div className="flex items-center gap-6 border-b border-white/20 pb-3 mb-6">
          <button
            type="button"
            onClick={() => setAuthMode('clerk')}
            className={`text-sm font-bold transition-all relative py-1 ${
              authMode === 'clerk' ? 'text-white' : 'text-white/50 hover:text-white'
            }`}
          >
            Clerk Auth
            {authMode === 'clerk' && (
              <span className="absolute bottom-0 left-0 right-0 h-0.5 bg-amber-400 rounded-full" />
            )}
          </button>
          <button
            type="button"
            onClick={() => setAuthMode('credentials')}
            className={`text-sm font-bold transition-all relative py-1 ${
              authMode === 'credentials' ? 'text-white' : 'text-white/50 hover:text-white'
            }`}
          >
            Master Password
            {authMode === 'credentials' && (
              <span className="absolute bottom-0 left-0 right-0 h-0.5 bg-amber-400 rounded-full" />
            )}
          </button>
        </div>

        {/* CLERK AUTH MODE */}
        {authMode === 'clerk' && (
          <div>
            {isLoaded && isSignedIn ? (
              <div className="py-4 text-sm text-amber-300 font-medium">
                Opening Super Admin Control Center...
              </div>
            ) : (
              <SignIn
                routing="hash"
                fallbackRedirectUrl="/owner-dashboard"
                forceRedirectUrl="/owner-dashboard"
                appearance={{
                  elements: {
                    rootBox: 'w-full !bg-transparent !shadow-none !border-none !p-0',
                    card: '!bg-transparent !shadow-none !border-none !p-0',
                    cardBox: '!bg-transparent !shadow-none !border-none !p-0',
                    header: 'hidden',
                    footer: '!bg-transparent !text-white/60 !text-xs !border-none',
                    formButtonPrimary:
                      '!bg-amber-600 hover:!bg-amber-700 !text-white !text-sm !font-bold !uppercase !tracking-wide !rounded-xl !shadow-lg !py-3 !transition-all',
                    formFieldInput:
                      '!bg-white/15 !border !border-white/30 focus:!border-amber-400 !text-sm !rounded-xl !text-white placeholder:!text-white/50 !backdrop-blur-sm',
                    formFieldLabel: '!text-xs !font-bold !text-white/90',
                    footerActionLink: '!text-amber-300 !font-bold hover:!underline',
                    dividerText: '!text-xs !text-white/50',
                    dividerLine: '!bg-white/20',
                  },
                }}
              />
            )}
          </div>
        )}

        {/* CREDENTIALS MODE */}
        {authMode === 'credentials' && (
          <form onSubmit={handleCredentialsSubmit} className="space-y-4">
            {errorMsg && (
              <div className="p-3 rounded-xl bg-red-500/20 border border-red-400/40 text-red-200 text-xs font-medium">
                {errorMsg}
              </div>
            )}
            <div>
              <label className="block text-xs font-bold text-white/90 mb-1">Super Admin Email</label>
              <input
                type="email"
                required
                value={adminEmail}
                onChange={(e) => setAdminEmail(e.target.value)}
                className="w-full px-4 py-3 rounded-xl bg-white/15 border border-white/30 text-white placeholder:text-white/40 text-sm backdrop-blur-sm focus:outline-none focus:border-amber-400"
              />
            </div>
            <div>
              <label className="block text-xs font-bold text-white/90 mb-1">Master Password</label>
              <input
                type="password"
                required
                placeholder="Enter administrator password"
                value={adminPassword}
                onChange={(e) => setAdminPassword(e.target.value)}
                className="w-full px-4 py-3 rounded-xl bg-white/15 border border-white/30 text-white placeholder:text-white/40 text-sm backdrop-blur-sm focus:outline-none focus:border-amber-400"
              />
            </div>
            <button
              type="submit"
              disabled={isLoading}
              className="w-full py-3.5 px-4 rounded-xl text-sm font-bold uppercase tracking-wide text-white bg-amber-600 hover:bg-amber-700 shadow-lg flex items-center justify-center gap-2 transition-all disabled:opacity-50"
            >
              <KeyRound className="w-4 h-4" />
              {isLoading ? 'Authenticating...' : 'Access Super Admin'}
            </button>
          </form>
        )}

        {/* Back to Merchant */}
        <div className="mt-10 pt-4 border-t border-white/15">
          <a
            href="/merchant-login"
            className="inline-flex items-center gap-1.5 text-xs text-white/50 hover:text-white/80 transition-colors"
          >
            <Lock className="w-3 h-3" />
            Merchant Terminal — Go to Merchant Login
          </a>
        </div>

        <div className="mt-4 text-xs text-white/30">
          Powered by Disha Nitish Technologies
        </div>
      </div>
    </div>
  )
}
