import React from 'react'
import { useUser, UserButton } from '@clerk/react'
import { Smartphone, Activity, ShieldCheck } from 'lucide-react'

export const AgentPortal: React.FC = () => {
  const { isSignedIn } = useUser()

  return (
    <div
      className="min-h-screen bg-[#09090b] text-zinc-100 p-6 sm:p-10"
      style={{
        backgroundImage:
          'radial-gradient(ellipse 80% 50% at 50% -20%, rgba(16, 185, 129, 0.10), transparent)',
      }}
    >
      <div className="max-w-6xl mx-auto space-y-8">
        <header className="flex items-center justify-between border-b border-white/[0.08] pb-5">
          <div>
            <div className="text-xs font-mono font-bold uppercase tracking-wider text-emerald-400">
              DISHA 8.2 // AGENT OPERATIONS
            </div>
            <h1 className="text-2xl font-extrabold text-white mt-1">Agent Portal</h1>
          </div>
          <div className="flex items-center gap-4">
            <a
              href="/merchant-portal"
              className="px-4 py-2 rounded-lg text-xs font-bold bg-[#18181b] hover:bg-zinc-800 border border-white/[0.12] text-zinc-200"
            >
              Merchant Portal
            </a>
            {isSignedIn && <UserButton />}
          </div>
        </header>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="p-5 rounded-xl bg-[#121215] border border-white/[0.08] border-t-2 border-t-emerald-500">
            <div className="text-[11px] font-mono uppercase tracking-wider text-zinc-400">
              Active Checkouts
            </div>
            <div className="text-3xl font-extrabold text-white mt-2">0</div>
            <div className="text-xs text-zinc-400 mt-1.5">Waiting for payment</div>
          </div>

          <div className="p-5 rounded-xl bg-[#121215] border border-white/[0.08] border-t-2 border-t-violet-500">
            <div className="text-[11px] font-mono uppercase tracking-wider text-zinc-400">
              Daily Cap
            </div>
            <div className="text-3xl font-extrabold text-white mt-2">₹70,000</div>
            <div className="text-xs text-zinc-400 mt-1.5">Per observer device</div>
          </div>

          <div className="p-5 rounded-xl bg-[#121215] border border-white/[0.08] border-t-2 border-t-cyan-500">
            <div className="text-[11px] font-mono uppercase tracking-wider text-zinc-400">
              Device Status
            </div>
            <div className="text-lg font-bold text-cyan-400 mt-3 flex items-center gap-2">
              <Smartphone className="w-4 h-4" />
              <span>Ready to Pair</span>
            </div>
            <div className="text-xs text-zinc-400 mt-1.5">Android observer runtime</div>
          </div>
        </div>

        <div className="p-6 rounded-xl bg-[#121215] border border-white/[0.08] flex items-center gap-4">
          <ShieldCheck className="w-8 h-8 text-emerald-400 shrink-0" />
          <div>
            <h2 className="text-base font-bold text-white flex items-center gap-2">
              <Activity className="w-4 h-4 text-emerald-400" />
              <span>Non-Custodial Agent Verification</span>
            </h2>
            <p className="text-sm text-zinc-400 mt-1">
              Observer devices correlate incoming bank notifications directly with checkout orders.
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
