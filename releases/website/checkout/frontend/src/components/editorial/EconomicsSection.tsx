import React, { useState } from 'react'
import { Calculator, ArrowRight, IndianRupee, Sparkles } from 'lucide-react'

export const EconomicsSection: React.FC = () => {
  // Inputs
  const [annualVolume, setAnnualVolume] = useState<number>(250000000) // ₹25 Crores
  const [currentFeeRate, setCurrentFeeRate] = useState<number>(2.0) // 2.0%
  const [currentSubscriptions, setCurrentSubscriptions] = useState<number>(120000) // ₹1.2L / yr
  const [currentMaintenance, setCurrentMaintenance] = useState<number>(60000) // ₹60k / yr
  const [dishaSetupCost, setDishaSetupCost] = useState<number>(450000) // ₹4.5L one-time
  const [dishaAnnualSupport, setDishaAnnualSupport] = useState<number>(120000) // ₹1.2L / yr

  // Math
  const mdrAmount = (annualVolume * currentFeeRate) / 100
  const gstAmount = mdrAmount * 0.18
  const currentTotalAnnualCost = mdrAmount + gstAmount + currentSubscriptions + currentMaintenance

  // 3-year projected cumulative costs
  const currentThreeYearCost = currentTotalAnnualCost * 3
  const dishaThreeYearCost = dishaSetupCost + dishaAnnualSupport * 3
  const netRetainedThreeYears = Math.max(0, currentThreeYearCost - dishaThreeYearCost)
  const netRetainedAnnual = Math.max(0, currentTotalAnnualCost - dishaAnnualSupport)

  const formatINR = (val: number): string => {
    if (val >= 10000000) {
      return `₹${(val / 10000000).toFixed(2)} Cr`
    }
    if (val >= 100000) {
      return `₹${(val / 100000).toFixed(2)} Lakh`
    }
    return `₹${Math.round(val).toLocaleString('en-IN')}`
  }

  return (
    <section id="economics" className="py-28 bg-[#0D1110] text-white border-b border-white/10">
      <div className="max-w-7xl mx-auto px-6 sm:px-8 lg:px-12 text-left">
        
        {/* Section Eyebrow */}
        <div className="text-xs font-mono font-bold tracking-widest uppercase text-[#34D399] mb-6">
          Commercial Viability
        </div>

        {/* Section Headline */}
        <div className="max-w-4xl mb-12">
          <h2 className="text-3xl sm:text-5xl lg:text-[52px] font-brand font-bold tracking-[-0.035em] leading-[1.14] text-white mb-6">
            A business should grow without its payment technology expenditure growing in equal proportion.
          </h2>
          <p className="text-lg text-white/80 font-sans leading-relaxed">
            For businesses using commercial aggregator platforms, percentage-based fees (MDR), gateway subscriptions, integration maintenance, and 18% GST can absorb significant operating capital. DISHA 8.2 decouples transaction volume from infrastructure expense.
          </p>
        </div>

        {/* Interactive Cost-of-Ownership Comparison Matrix (Unified Dark Obsidian, Zero Clutter) */}
        <div className="p-8 sm:p-12 rounded-3xl bg-[#141B18] border border-white/10 shadow-2xl space-y-12">
          
          <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-6 border-b border-white/10 gap-4">
            <div className="flex items-center gap-3">
              <Calculator className="w-6 h-6 text-[#34D399]" />
              <span className="font-brand font-bold text-xl text-white">
                3-Year Cost-of-Ownership Model
              </span>
            </div>
            <div className="text-xs font-mono text-[#B5F5D8] uppercase tracking-wider">
              Real-Time Financial Projection
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10">
            
            {/* Input Controls (Left 6 Cols) */}
            <div className="lg:col-span-6 space-y-6">
              
              {/* Annual Volume Slider */}
              <div className="space-y-2">
                <div className="flex justify-between items-center text-sm font-semibold text-white/90">
                  <label htmlFor="annual-volume">Annual Digital UPI Volume</label>
                  <span className="font-mono text-base font-bold text-[#34D399]">
                    {formatINR(annualVolume)}
                  </span>
                </div>
                <input
                  id="annual-volume"
                  type="range"
                  min={10000000} // 1 Cr
                  max={2000000000} // 200 Cr
                  step={10000000}
                  value={annualVolume}
                  onChange={(e) => setAnnualVolume(Number(e.target.value))}
                  className="w-full accent-[#34D399] cursor-pointer bg-white/10 rounded-lg h-2"
                />
                <div className="flex justify-between text-[11px] font-mono text-white/40">
                  <span>₹1 Cr</span>
                  <span>₹50 Cr</span>
                  <span>₹100 Cr</span>
                  <span>₹200 Cr</span>
                </div>
              </div>

              {/* Current Gateway Fee Rate Slider */}
              <div className="space-y-2">
                <div className="flex justify-between items-center text-sm font-semibold text-white/90">
                  <label htmlFor="fee-rate">Average Intermediary Toll Rate</label>
                  <span className="font-mono text-base font-bold text-[#34D399]">
                    {currentFeeRate.toFixed(2)}% + 18% GST
                  </span>
                </div>
                <input
                  id="fee-rate"
                  type="range"
                  min={0.5}
                  max={3.0}
                  step={0.1}
                  value={currentFeeRate}
                  onChange={(e) => setCurrentFeeRate(Number(e.target.value))}
                  className="w-full accent-[#34D399] cursor-pointer bg-white/10 rounded-lg h-2"
                />
                <div className="flex justify-between text-[11px] font-mono text-white/40">
                  <span>0.5%</span>
                  <span>1.5%</span>
                  <span>2.0%</span>
                  <span>3.0%</span>
                </div>
              </div>

              {/* Subscriptions & Maintenance */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
                <div className="p-4 rounded-xl bg-white/5 border border-white/10">
                  <label className="block text-xs font-mono text-white/50 uppercase mb-1">
                    Annual Subscriptions
                  </label>
                  <div className="text-base font-bold font-mono text-white">
                    {formatINR(currentSubscriptions)} / yr
                  </div>
                </div>

                <div className="p-4 rounded-xl bg-white/5 border border-white/10">
                  <label className="block text-xs font-mono text-white/50 uppercase mb-1">
                    Gateway Maintenance
                  </label>
                  <div className="text-base font-bold font-mono text-white">
                    {formatINR(currentMaintenance)} / yr
                  </div>
                </div>
              </div>

            </div>

            {/* Results Projection (Right 6 Cols) */}
            <div className="lg:col-span-6 p-8 rounded-2xl bg-[#08785C]/15 border border-[#34D399]/30 flex flex-col justify-between space-y-6">
              
              <div className="space-y-4">
                <div className="text-xs font-mono font-bold uppercase tracking-wider text-[#B5F5D8]">
                  Retained Enterprise Capital
                </div>

                <div>
                  <div className="text-4xl sm:text-6xl font-brand font-black text-white tracking-tight">
                    {formatINR(netRetainedThreeYears)}
                  </div>
                  <div className="text-sm font-sans text-white/70 mt-1">
                    3-Year Projected Retained Earnings (vs Aggregator MDR)
                  </div>
                </div>
              </div>

              <div className="space-y-3 pt-4 border-t border-white/10 text-xs font-mono">
                <div className="flex justify-between items-center text-white/70">
                  <span>Projected 3-Year Aggregator Spend:</span>
                  <span className="font-bold text-rose-300">{formatINR(currentThreeYearCost)}</span>
                </div>

                <div className="flex justify-between items-center text-white/70">
                  <span>DISHA 8.2 Fixed Infrastructure:</span>
                  <span className="font-bold text-[#B5F5D8]">{formatINR(dishaThreeYearCost)}</span>
                </div>

                <div className="flex justify-between items-center text-white pt-2 border-t border-white/10 font-bold text-sm">
                  <span>Net Annual Capital Retained:</span>
                  <span className="text-[#34D399] font-mono">{formatINR(netRetainedAnnual)} / yr</span>
                </div>
              </div>

              <a
                href="#enterprise"
                className="w-full inline-flex items-center justify-center gap-2 py-3.5 px-6 rounded-xl bg-[#08785C] hover:bg-[#065440] text-white font-bold text-xs uppercase tracking-wider transition-all shadow-md group"
              >
                <span>Request Custom Commercial Audit</span>
                <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
              </a>

            </div>

          </div>

        </div>

      </div>
    </section>
  )
}
