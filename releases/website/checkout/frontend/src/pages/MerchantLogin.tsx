import React, { useState, useEffect } from 'react'
import { SignIn, useUser } from '@clerk/react'
import { useNavigate } from 'react-router-dom'
import { ShieldCheck, Lock, ExternalLink, Send, CheckCircle2 } from 'lucide-react'

import himalayaBg from '../assets/disha-himalaya-login.jpg'

export const MerchantLogin: React.FC = () => {
  const { isLoaded, isSignedIn } = useUser()
  const navigate = useNavigate()
  const [activeTab, setActiveTab] = useState<'login' | 'request'>('login')

  // Request Access form state
  const [businessName, setBusinessName] = useState('')
  const [contact, setContact] = useState('')
  const [submitted, setSubmitted] = useState(false)

  useEffect(() => {
    if (isLoaded && isSignedIn) {
      navigate('/merchant-portal', { replace: true })
    }
  }, [isLoaded, isSignedIn, navigate])

  const handleRequestSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!businessName || !contact) return
    setSubmitted(true)
  }

  return (
    <div className="relative min-h-screen w-full flex items-center justify-end overflow-hidden p-6 sm:p-12 lg:p-16">
      {/* Himalayan sunrise background */}
      <div
        className="absolute inset-0 bg-cover bg-center"
        style={{ backgroundImage: `url(${himalayaBg})` }}
        aria-hidden="true"
      />
      {/* Dark overlay — left side reads clearly, right side glows */}
      <div className="absolute inset-0 bg-gradient-to-r from-black/60 via-black/40 to-black/50 pointer-events-none" />
      <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-transparent to-black/30 pointer-events-none" />

      {/* Floating Login Panel — no box, no border card */}
      <div className="relative z-20 w-full max-w-sm sm:max-w-md text-white my-auto">

        {/* Header */}
        <div className="mb-6 text-left">
          <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#B5F5D8] mb-2">
            <ShieldCheck className="w-4 h-4" />
            <span>Merchant Access</span>
          </div>
          <h1 className="text-4xl font-black tracking-tight text-white">
            Merchant Login
          </h1>
          <p className="text-sm text-white/70 mt-1">
            DISHA 8.2 — Zero Toll for Money Transfer
          </p>
        </div>

        {/* Tab Switcher */}
        <div className="flex items-center gap-6 border-b border-white/20 pb-3 mb-6">
          <button
            type="button"
            onClick={() => setActiveTab('login')}
            className={`text-sm font-bold transition-all relative py-1 ${
              activeTab === 'login' ? 'text-white' : 'text-white/50 hover:text-white'
            }`}
          >
            Sign In
            {activeTab === 'login' && (
              <span className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#34D399] rounded-full" />
            )}
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('request')}
            className={`text-sm font-bold transition-all relative py-1 ${
              activeTab === 'request' ? 'text-white' : 'text-white/50 hover:text-white'
            }`}
          >
            Request Access
            {activeTab === 'request' && (
              <span className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#34D399] rounded-full" />
            )}
          </button>
        </div>

        {/* SIGN IN TAB */}
        {activeTab === 'login' && (
          <div>
            {isLoaded && isSignedIn ? (
              <div className="py-4 text-sm text-[#B5F5D8] font-medium">
                Opening Merchant SaaS workspace...
              </div>
            ) : (
              <div>
                <SignIn
                  routing="hash"
                  fallbackRedirectUrl="/merchant-portal"
                  forceRedirectUrl="/merchant-portal"
                  appearance={{
                    elements: {
                      rootBox: 'w-full !bg-transparent !shadow-none !border-none !p-0',
                      card: '!bg-transparent !shadow-none !border-none !p-0',
                      cardBox: '!bg-transparent !shadow-none !border-none !p-0',
                      header: 'hidden',
                      footer: '!bg-transparent !text-white/60 !text-xs !border-none',
                      formButtonPrimary:
                        '!bg-[#08785C] hover:!bg-[#065440] !text-white !text-sm !font-bold !uppercase !tracking-wide !rounded-xl !shadow-lg !py-3 !transition-all',
                      formFieldInput:
                        '!bg-white/15 !border !border-white/30 focus:!border-[#34D399] !text-sm !rounded-xl !text-white placeholder:!text-white/50 !backdrop-blur-sm',
                      formFieldLabel: '!text-xs !font-bold !text-white/90',
                      footerActionLink: '!text-[#34D399] !font-bold hover:!underline',
                      dividerText: '!text-xs !text-white/50',
                      dividerLine: '!bg-white/20',
                    },
                  }}
                />
              </div>
            )}
          </div>
        )}

        {/* REQUEST ACCESS TAB */}
        {activeTab === 'request' && (
          <div>
            {submitted ? (
              <div className="py-4 space-y-3">
                <div className="inline-flex items-center gap-2 text-[#34D399]">
                  <CheckCircle2 className="w-5 h-5" />
                  <span className="font-bold text-sm">Request Received</span>
                </div>
                <p className="text-xs text-white/80 leading-relaxed">
                  Onboarding queued for <strong className="text-white">{businessName}</strong>. Our engineer will contact you at <strong className="text-white">{contact}</strong>.
                </p>
                <button
                  type="button"
                  onClick={() => { setSubmitted(false); setActiveTab('login') }}
                  className="text-xs text-[#34D399] underline hover:text-white font-bold pt-2 block"
                >
                  Return to Sign In
                </button>
              </div>
            ) : (
              <form onSubmit={handleRequestSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-bold text-white/90 mb-1">Business Name</label>
                  <input
                    type="text"
                    required
                    value={businessName}
                    onChange={(e) => setBusinessName(e.target.value)}
                    placeholder="Your company or store name"
                    className="w-full px-4 py-3 rounded-xl bg-white/15 border border-white/30 text-white placeholder:text-white/40 text-sm backdrop-blur-sm focus:outline-none focus:border-[#34D399]"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold text-white/90 mb-1">Email or Mobile</label>
                  <input
                    type="text"
                    required
                    value={contact}
                    onChange={(e) => setContact(e.target.value)}
                    placeholder="merchant@company.in or +91 98765 43210"
                    className="w-full px-4 py-3 rounded-xl bg-white/15 border border-white/30 text-white placeholder:text-white/40 text-sm backdrop-blur-sm focus:outline-none focus:border-[#34D399]"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full py-3.5 px-4 rounded-xl text-sm font-bold uppercase tracking-wide text-white bg-[#08785C] hover:bg-[#065440] shadow-lg flex items-center justify-center gap-2 transition-all"
                >
                  <Send className="w-4 h-4" />
                  Submit Request
                </button>
              </form>
            )}
          </div>
        )}

        {/* Super Admin link */}
        <div className="mt-10 pt-4 border-t border-white/15">
          <a
            href="/superadmin-login"
            className="inline-flex items-center gap-1.5 text-xs text-white/50 hover:text-white/80 transition-colors"
          >
            <Lock className="w-3 h-3" />
            Super Admin Gateway
            <ExternalLink className="w-3 h-3" />
          </a>
        </div>

        {/* Attribution */}
        <div className="mt-4 text-xs text-white/30">
          Powered by Disha Nitish Technologies
        </div>
      </div>
    </div>
  )
}
