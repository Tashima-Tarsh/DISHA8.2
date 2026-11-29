import React from 'react'
import { ArrowRight, ShieldCheck, Check } from 'lucide-react'

export const OwnershipSection: React.FC = () => {
  return (
    <section id="platform" className="py-28 bg-[#0D1110] text-white border-b border-white/10">
      <div className="max-w-7xl mx-auto px-6 sm:px-8 lg:px-12 text-left">
        
        {/* Editorial Eyebrow */}
        <div className="text-xs font-mono font-bold tracking-widest uppercase text-[#34D399] mb-6">
          The Non-Custodial Standard
        </div>

        {/* Section Headline */}
        <h2 className="text-3xl sm:text-5xl lg:text-[52px] font-brand font-bold tracking-[-0.035em] leading-[1.14] text-white max-w-4xl mb-12">
          Your business has worked for every rupee it earns, and the infrastructure supporting that revenue should respect financial ownership.
        </h2>

        {/* 2-Column Editorial Composition */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-start">
          
          {/* Left Text Narrative */}
          <div className="lg:col-span-7 space-y-6 text-lg sm:text-[20px] text-white/80 font-sans leading-[1.7]">
            <p>
              DISHA 8.2 is designed as a non-custodial payment technology environment. Customers continue to use supported payment methods through the existing UPI network, while eligible payments follow the banking network directly to the merchant’s registered receiving account.
            </p>

            <p>
              Rather than positioning itself between a business and its funds, DISHA focuses on the technology surrounding payment activity, providing a foundation for greater visibility, operational control and informed transaction management.
            </p>

            <div className="pt-4 space-y-3.5 text-sm font-medium text-white/90">
              <div className="flex items-start gap-3">
                <div className="w-5 h-5 rounded-full bg-[#34D399]/20 text-[#34D399] flex items-center justify-center shrink-0 mt-0.5">
                  <Check className="w-3.5 h-3.5" />
                </div>
                <span>Direct bank-to-bank settlement into your RBI-regulated commercial account</span>
              </div>

              <div className="flex items-start gap-3">
                <div className="w-5 h-5 rounded-full bg-[#34D399]/20 text-[#34D399] flex items-center justify-center shrink-0 mt-0.5">
                  <Check className="w-3.5 h-3.5" />
                </div>
                <span>Zero intermediary escrow accounts, nodal delays, or clearing float</span>
              </div>

              <div className="flex items-start gap-3">
                <div className="w-5 h-5 rounded-full bg-[#34D399]/20 text-[#34D399] flex items-center justify-center shrink-0 mt-0.5">
                  <Check className="w-3.5 h-3.5" />
                </div>
                <span>Autonomous webhook synchronization directly between bank switches and internal ERP</span>
              </div>
            </div>
          </div>

          {/* Right Flow Diagram Card (Unified Dark Slate, Zero Box Clutter) */}
          <div className="lg:col-span-5 p-8 sm:p-10 rounded-2xl bg-[#141B18] border border-white/10 space-y-6 shadow-xl">
            <div className="flex items-center gap-3 text-xs font-mono font-bold tracking-wider text-[#B5F5D8] uppercase">
              <ShieldCheck className="w-4 h-4 text-[#34D399]" />
              <span>Capital Movement Path</span>
            </div>

            <div className="space-y-4 font-mono text-xs">
              <div className="p-4 rounded-xl bg-white/5 border border-white/10 space-y-1">
                <div className="text-white/50 text-[10px] uppercase">Customer Payment</div>
                <div className="text-white font-semibold text-sm">Consumer UPI App (PhonePe, GPay, Paytm)</div>
              </div>

              <div className="flex justify-center text-[#34D399]">
                <ArrowRight className="w-4 h-4 rotate-90" />
              </div>

              <div className="p-4 rounded-xl bg-[#08785C]/20 border border-[#34D399]/40 space-y-1">
                <div className="text-[#B5F5D8] text-[10px] uppercase font-bold">DISHA 8.2 Telemetry Switch</div>
                <div className="text-white font-semibold text-sm">Intelligent Routing &bull; Zero Fund Custody</div>
              </div>

              <div className="flex justify-center text-[#34D399]">
                <ArrowRight className="w-4 h-4 rotate-90" />
              </div>

              <div className="p-4 rounded-xl bg-white/5 border border-white/10 space-y-1">
                <div className="text-white/50 text-[10px] uppercase">Instant Direct Deposit</div>
                <div className="text-[#34D399] font-bold text-sm">Merchant Regulated Current Account</div>
              </div>
            </div>

            <p className="text-xs text-white/60 leading-relaxed font-sans pt-2 border-t border-white/10">
              DISHA 8.2 verifies settlement telemetry at the rail level without touching the capital stream.
            </p>
          </div>

        </div>
      </div>
    </section>
  )
}
