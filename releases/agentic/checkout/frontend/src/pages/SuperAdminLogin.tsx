import React, { useEffect } from 'react'
import { SignIn, useUser } from '@clerk/react'
import { useNavigate } from 'react-router-dom'
import { ShieldAlert, Lock } from 'lucide-react'

import himalayaBg from '../assets/disha-himalaya-login.jpg'

export const SuperAdminLogin: React.FC = () => {
  const { isLoaded, isSignedIn } = useUser()
  const navigate = useNavigate()
  useEffect(() => {
    if (isLoaded && isSignedIn) {
      navigate('/owner-dashboard', { replace: true })
    }
  }, [isLoaded, isSignedIn, navigate])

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
