import React from 'react'
import { Activity, ShieldCheck, Cpu, GitCompare, CheckCircle2 } from 'lucide-react'

export const IntelligenceSection: React.FC = () => {
  return (
    <section id="intelligence" className="py-28 bg-[#0D1110] text-white border-b border-white/10">
      <div className="max-w-7xl mx-auto px-6 sm:px-8 lg:px-12 text-left">
        
        {/* Eyebrow */}
        <div className="text-xs font-mono font-bold tracking-widest uppercase text-[#34D399] mb-6">
          Autonomous Multi-Agent Telemetry
        </div>

        {/* Headline */}
        <div className="max-w-4xl mb-16">
          <h2 className="text-3xl sm:text-5xl lg:text-[52px] font-brand font-bold tracking-[-0.035em] leading-[1.14] text-white mb-6">
            Behind every transaction is an intelligent, deterministic verification process.
          </h2>
          <p className="text-lg text-white/80 font-sans leading-relaxed">
            Rather than relying on generic batch settlement files or external aggregator status polling, DISHA 8.2 operates 4 coordinated agentic channels that continuously verify settlement telemetry directly across rail switches.
          </p>
        </div>

        {/* 4 Agentic Channels (Unified Dark Obsidian, High Readability) */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          
          {/* Channel 1 */}
          <div className="p-8 rounded-2xl bg-[#141B18] border border-white/10 hover:border-[#34D399]/40 transition-all space-y-4 shadow-xl">
            <div className="w-10 h-10 rounded-xl bg-[#08785C]/20 border border-[#34D399]/30 flex items-center justify-center text-[#34D399]">
              <Cpu className="w-5 h-5" />
            </div>
            <div className="text-xs font-mono text-[#B5F5D8] uppercase font-bold tracking-wider">
              Channel 01
            </div>
            <h3 className="text-lg font-bold font-brand text-white">
              Debit Switch Observer
            </h3>
            <p className="text-sm text-white/70 leading-relaxed font-sans">
              Monitors the payer bank’s immediate debit response string, validating NPCI RRN integrity within 180 milliseconds.
            </p>
          </div>

          {/* Channel 2 */}
          <div className="p-8 rounded-2xl bg-[#141B18] border border-white/10 hover:border-[#34D399]/40 transition-all space-y-4 shadow-xl">
            <div className="w-10 h-10 rounded-xl bg-[#08785C]/20 border border-[#34D399]/30 flex items-center justify-center text-[#34D399]">
              <Activity className="w-5 h-5" />
            </div>
            <div className="text-xs font-mono text-[#B5F5D8] uppercase font-bold tracking-wider">
              Channel 02
            </div>
            <h3 className="text-lg font-bold font-brand text-white">
              Credit Leg Confirmation
            </h3>
            <p className="text-sm text-white/70 leading-relaxed font-sans">
              Validates that funds have physically settled into the merchant’s destination current account via direct core banking API.
            </p>
          </div>

          {/* Channel 3 */}
          <div className="p-8 rounded-2xl bg-[#141B18] border border-white/10 hover:border-[#34D399]/40 transition-all space-y-4 shadow-xl">
            <div className="w-10 h-10 rounded-xl bg-[#08785C]/20 border border-[#34D399]/30 flex items-center justify-center text-[#34D399]">
              <GitCompare className="w-5 h-5" />
            </div>
            <div className="text-xs font-mono text-[#B5F5D8] uppercase font-bold tracking-wider">
              Channel 03
            </div>
            <h3 className="text-lg font-bold font-brand text-white">
              Receiver Reconciliation
            </h3>
            <p className="text-sm text-white/70 leading-relaxed font-sans">
              Reconciles client POS, e-commerce cart, or ERP invoice IDs against settled banking UTRs with zero human intervention.
            </p>
          </div>

          {/* Channel 4 */}
          <div className="p-8 rounded-2xl bg-[#141B18] border border-white/10 hover:border-[#34D399]/40 transition-all space-y-4 shadow-xl">
            <div className="w-10 h-10 rounded-xl bg-[#08785C]/20 border border-[#34D399]/30 flex items-center justify-center text-[#34D399]">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div className="text-xs font-mono text-[#B5F5D8] uppercase font-bold tracking-wider">
              Channel 04
            </div>
            <h3 className="text-lg font-bold font-brand text-white">
              Truth Consensus Protocol
            </h3>
            <p className="text-sm text-white/70 leading-relaxed font-sans">
              Enforces multi-channel agreement before triggering merchant order fulfillment or inventory release webhooks.
            </p>
          </div>

        </div>

      </div>
    </section>
  )
}
