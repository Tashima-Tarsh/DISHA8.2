import React, { useState } from 'react'
import { ShoppingBag, Truck, Factory, Store, ShieldCheck, Check } from 'lucide-react'

export const EnterpriseEnvironment: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'retail' | 'd2c' | 'logistics' | 'manufacturing'>('retail')

  const environments = {
    retail: {
      title: 'Organised Multi-Store Retail',
      subtitle: 'Nationwide Point-of-Sale Orchestration',
      description:
        'For retail chains processing thousands of in-store counter checkouts daily. DISHA 8.2 links store POS hardware directly to corporate banking switches, ensuring instant cash register reconciliation and eliminating card swipe rental fees and aggregator float.',
      metrics: [
        { label: 'Counter Reconciliation', val: '< 250ms' },
        { label: 'Intermediary Float', val: '0 Hours' },
        { label: 'POS Terminal Rent Saved', val: '100%' },
      ],
      features: [
        'Dynamic counter QR display integration',
        'Multi-lane store hierarchy management',
        'Direct HDFC / ICICI / SBI corporate gateway linkage',
        'Instant audio and digital counter confirmation',
      ],
    },
    d2c: {
      title: 'High-Growth D2C & E-Commerce',
      subtitle: 'Frictionless Web & Mobile Checkout',
      description:
        'For high-velocity digital consumer brands where checkout conversion directly impacts top-line growth. DISHA 8.2 bypasses third-party gateway redirects, orchestrating native UPI intent flows that settle instantly into merchant bank accounts without rolling reserves.',
      metrics: [
        { label: 'Intent Success Rate', val: '94.8%' },
        { label: 'Escrow Reserve Kept', val: '0%' },
        { label: 'Refund Turnaround', val: '< 2 mins' },
      ],
      features: [
        'Zero-redirect native Android & iOS intent sheets',
        'Instant abandoned checkout re-engagement',
        'Real-time automated webhook order dispatch',
        'Multi-VPA fraud anomaly scoring',
      ],
    },
    logistics: {
      title: 'Logistics, Fleet & Supply Chains',
      subtitle: 'Real-Time Delivery & Driver Remittance',
      description:
        'For supply chain operators, courier fleets, and hyper-local delivery platforms managing distributed field operations. Collect Cash-on-Delivery payments digitally with instant driver settlement confirmation directly into central treasury accounts.',
      metrics: [
        { label: 'Field Cash Elimination', val: '88%' },
        { label: 'Remittance Lag', val: '0 Days' },
        { label: 'Driver Reconciliation', val: 'Instant' },
      ],
      features: [
        'Driver mobile app dynamic QR generation',
        'Geo-fenced delivery payment validation',
        'Central treasury ledger synchronization',
        'Automated driver incentive settlement',
      ],
    },
    manufacturing: {
      title: 'Industrial B2B & Manufacturing',
      subtitle: 'Dealer Invoicing & High-Ticket Collections',
      description:
        'For large manufacturers and distributors handling wholesale dealer collections. Replace slow RTGS/NEFT matching and paper cheques with instant high-value UPI collections mapped automatically to SAP, Oracle, and Tally ERP systems.',
      metrics: [
        { label: 'Dealer Invoice Match', val: '100% Auto' },
        { label: 'Ledger Posting Delay', val: '0 Seconds' },
        { label: 'Credit Limit Refresh', val: 'Real-Time' },
      ],
      features: [
        'Virtual account and static dealer UPI assignment',
        'SAP / Oracle ERP bi-directional sync',
        'Instant dealer credit line restoration',
        'Automated GST e-invoice receipt generation',
      ],
    },
  }

  const current = environments[activeTab]

  return (
    <section id="enterprise" className="py-28 bg-[#0D1110] text-white border-b border-white/10">
      <div className="max-w-7xl mx-auto px-6 sm:px-8 lg:px-12 text-left">
        
        {/* Eyebrow */}
        <div className="text-xs font-mono font-bold tracking-widest uppercase text-[#34D399] mb-6">
          Architected For Scale
        </div>

        {/* Section Headline */}
        <div className="max-w-4xl mb-14">
          <h2 className="text-3xl sm:text-5xl lg:text-[52px] font-brand font-bold tracking-[-0.035em] leading-[1.14] text-white mb-6">
            Engineered for high-volume Indian enterprise commerce.
          </h2>
          <p className="text-lg text-white/80 font-sans leading-relaxed">
            Whether managing thousands of multi-store checkout counters, high-velocity digital checkouts, logistics fleets, or B2B distributor networks, DISHA 8.2 adapts to your operational topology.
          </p>
        </div>

        {/* Industry Tabs (Unified Dark Obsidian, Zero Clutter) */}
        <div className="flex flex-wrap items-center gap-3 pb-8 mb-10 border-b border-white/10">
          <button
            onClick={() => setActiveTab('retail')}
            className={`flex items-center gap-2.5 px-6 py-3 rounded-xl text-xs font-mono font-bold uppercase tracking-wider transition-all ${
              activeTab === 'retail'
                ? 'bg-[#08785C] text-white shadow-lg shadow-[#08785C]/30 border border-[#34D399]/40'
                : 'bg-white/5 text-white/60 hover:text-white border border-white/10'
            }`}
          >
            <Store className="w-4 h-4" />
            <span>Organised Retail</span>
          </button>

          <button
            onClick={() => setActiveTab('d2c')}
            className={`flex items-center gap-2.5 px-6 py-3 rounded-xl text-xs font-mono font-bold uppercase tracking-wider transition-all ${
              activeTab === 'd2c'
                ? 'bg-[#08785C] text-white shadow-lg shadow-[#08785C]/30 border border-[#34D399]/40'
                : 'bg-white/5 text-white/60 hover:text-white border border-white/10'
            }`}
          >
            <ShoppingBag className="w-4 h-4" />
            <span>D2C Brands</span>
          </button>

          <button
            onClick={() => setActiveTab('logistics')}
            className={`flex items-center gap-2.5 px-6 py-3 rounded-xl text-xs font-mono font-bold uppercase tracking-wider transition-all ${
              activeTab === 'logistics'
                ? 'bg-[#08785C] text-white shadow-lg shadow-[#08785C]/30 border border-[#34D399]/40'
                : 'bg-white/5 text-white/60 hover:text-white border border-white/10'
            }`}
          >
            <Truck className="w-4 h-4" />
            <span>Logistics &amp; Supply</span>
          </button>

          <button
            onClick={() => setActiveTab('manufacturing')}
            className={`flex items-center gap-2.5 px-6 py-3 rounded-xl text-xs font-mono font-bold uppercase tracking-wider transition-all ${
              activeTab === 'manufacturing'
                ? 'bg-[#08785C] text-white shadow-lg shadow-[#08785C]/30 border border-[#34D399]/40'
                : 'bg-white/5 text-white/60 hover:text-white border border-white/10'
            }`}
          >
            <Factory className="w-4 h-4" />
            <span>B2B Manufacturing</span>
          </button>
        </div>

        {/* Active Industry Panel */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-start">
          
          <div className="lg:col-span-7 space-y-6">
            <div>
              <div className="text-xs font-mono text-[#B5F5D8] uppercase tracking-wider font-bold mb-1">
                {current.subtitle}
              </div>
              <h3 className="text-2xl sm:text-4xl font-brand font-bold text-white tracking-tight">
                {current.title}
              </h3>
            </div>

            <p className="text-base sm:text-lg text-white/80 font-sans leading-relaxed">
              {current.description}
            </p>

            <div className="space-y-3 pt-2">
              {current.features.map((feat, idx) => (
                <div key={idx} className="flex items-center gap-3 text-sm text-white/90">
                  <div className="w-5 h-5 rounded-full bg-[#34D399]/20 text-[#34D399] flex items-center justify-center shrink-0">
                    <Check className="w-3.5 h-3.5" />
                  </div>
                  <span>{feat}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="lg:col-span-5 p-8 rounded-2xl bg-[#141B18] border border-white/10 space-y-6 shadow-xl">
            <div className="text-xs font-mono font-bold uppercase tracking-wider text-[#B5F5D8]">
              Operating Impact Metrics
            </div>

            <div className="space-y-5">
              {current.metrics.map((m, idx) => (
                <div key={idx} className="p-4 rounded-xl bg-white/5 border border-white/10">
                  <div className="text-2xl sm:text-3xl font-brand font-black text-white">
                    {m.val}
                  </div>
                  <div className="text-xs text-white/60 font-mono mt-1">
                    {m.label}
                  </div>
                </div>
              ))}
            </div>
          </div>

        </div>

      </div>
    </section>
  )
}
