import React, { useState, useEffect } from 'react'
import { ArrowRight, ChevronRight, ShieldCheck, Zap, Lock, Landmark, Sparkles } from 'lucide-react'

// Authentic Himalayan Visual Assets (Second and Third Images uploaded by user)
import himalayaSunrise from '../../assets/disha-himalaya-sunrise.jpg'
import himalayaRich from '../../assets/disha-himalaya-rich.jpg'

export const CinematicExperience: React.FC = () => {
  const [activeImageIndex, setActiveImageIndex] = useState(0)
  const images = [himalayaSunrise, himalayaRich]

  // Gently cross-fade between the two breathtaking Himalayan sunrise photographs every 9 seconds
  useEffect(() => {
    const timer = setInterval(() => {
      setActiveImageIndex((prev) => (prev + 1) % images.length)
    }, 9000)
    return () => clearInterval(timer)
  }, [images.length])

  return (
    <section className="relative w-full min-h-screen flex items-center justify-center overflow-hidden bg-[#0D1110] text-white">
      {/* ------------------------------------------------------------- */}
      {/* BREATHTAKING HIMALAYAN SUNRISE BACKGROUND PHOTOGRAPHS          */}
      {/* ------------------------------------------------------------- */}
      {images.map((img, idx) => (
        <div
          key={idx}
          className={`absolute inset-0 bg-cover bg-center transition-opacity duration-1000 ease-out will-change-transform ${
            idx === activeImageIndex ? 'opacity-100 scale-100' : 'opacity-0 scale-105 pointer-events-none'
          }`}
          style={{ backgroundImage: `url(${img})` }}
          aria-hidden="true"
        />
      ))}

      {/* High-Readability Deep Gradient Overlay: Darkens text area on the left, lets golden sunrise glow on the right */}
      <div className="absolute inset-0 bg-gradient-to-r from-[#0D1110] via-[#0D1110]/80 to-transparent pointer-events-none" />
      <div className="absolute inset-0 bg-gradient-to-t from-[#0D1110] via-[#0D1110]/40 to-[#0D1110]/70 pointer-events-none" />

      {/* Main Editorial Hero Content */}
      <div className="relative z-20 max-w-7xl mx-auto px-6 sm:px-8 lg:px-12 w-full pt-36 pb-24 text-left">
        <div className="max-w-3xl space-y-7">
          
          {/* Mandatory Flagship Tagline Badge (Pure Editorial, No Scene Numbers) */}
          <div className="inline-flex items-center gap-3 px-4 py-2 rounded-full bg-[#16201B]/90 border border-[#34D399]/40 backdrop-blur-md shadow-lg">
            <span className="w-2.5 h-2.5 rounded-full bg-[#34D399] animate-pulse" />
            <span className="text-xs sm:text-sm font-mono font-bold tracking-wider uppercase text-[#B5F5D8]">
              DISHA 8.2 IS ZERO TOLL FOR MONEY TRANSFER
            </span>
          </div>

          {/* Primary High-Contrast Headline (Satoshi / Brand Sans) */}
          <h1 className="text-4xl sm:text-6xl lg:text-[64px] font-brand font-extrabold tracking-[-0.035em] leading-[1.08] text-white drop-shadow-md">
            India has transformed the way it pays.{' '}
            <span className="text-[#34D399] font-serif italic font-normal">
              Own the infrastructure behind it.
            </span>
          </h1>

          {/* Editorial Subtitle */}
          <div className="text-xl sm:text-2xl font-brand font-semibold text-[#E5E0D5] tracking-tight">
            Your Business, Entirely in Your Control.
          </div>

          {/* Substantive Human-Written Editorial Description */}
          <p className="text-base sm:text-lg text-white/85 font-sans leading-[1.75] font-normal max-w-2xl">
            Digital payments are the lifeline of Indian commerce. DISHA 8.2 gives forward-thinking enterprises sovereign, non-custodial payment infrastructure. Customer funds settle directly into your commercial bank account through direct UPI switch connectivity—eliminating intermediary toll taxes, aggregator escrow float, and percentage-based transaction deductions.
          </p>

          {/* Core Architectural Pillars */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2">
            <div className="p-3.5 rounded-xl bg-white/5 border border-white/10 backdrop-blur-md">
              <div className="flex items-center gap-2 text-xs font-mono font-bold text-[#B5F5D8] uppercase mb-1">
                <Landmark className="w-4 h-4 text-[#34D399]" />
                <span>Zero Escrow Custody</span>
              </div>
              <p className="text-xs text-white/70">
                100% direct bank-to-bank settlement without nodal account holdbacks.
              </p>
            </div>

            <div className="p-3.5 rounded-xl bg-white/5 border border-white/10 backdrop-blur-md">
              <div className="flex items-center gap-2 text-xs font-mono font-bold text-[#B5F5D8] uppercase mb-1">
                <Zap className="w-4 h-4 text-[#34D399]" />
                <span>Zero Toll Tax</span>
              </div>
              <p className="text-xs text-white/70">
                Predictable enterprise licensing. Retain every single rupee you earn.
              </p>
            </div>

            <div className="p-3.5 rounded-xl bg-white/5 border border-white/10 backdrop-blur-md">
              <div className="flex items-center gap-2 text-xs font-mono font-bold text-[#B5F5D8] uppercase mb-1">
                <Lock className="w-4 h-4 text-[#34D399]" />
                <span>Self-Hosted Privacy</span>
              </div>
              <p className="text-xs text-white/70">
                Your keys, your customer transaction telemetry, inside your perimeter.
              </p>
            </div>
          </div>

          {/* Call to Actions */}
          <div className="flex flex-wrap items-center gap-4 pt-4">
            <a
              href="https://checkout.disha8-2.thenitishkr.in/agenticcheckouttest"
              className="inline-flex items-center gap-2.5 px-7 py-4 rounded-xl text-sm font-bold tracking-wide text-white bg-gradient-to-r from-[#08785C] via-[#047857] to-[#065440] hover:from-[#065440] hover:to-[#03523B] shadow-xl shadow-[#08785C]/40 border border-[#34D399]/40 transition-all group ring-2 ring-emerald-400/25"
            >
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-300 animate-ping" />
              <span>Try Live ₹1 Checkout</span>
              <Sparkles className="w-4 h-4 text-emerald-300 group-hover:rotate-12 transition-transform" />
            </a>

            <a
              href="#philosophy"
              className="inline-flex items-center gap-2.5 px-7 py-4 rounded-xl text-sm font-bold tracking-wide text-white bg-white/10 hover:bg-white/15 border border-white/20 backdrop-blur-md transition-all group"
            >
              <span>Explore The Platform</span>
              <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
            </a>

            <a
              href="#enterprise"
              className="inline-flex items-center gap-2 px-6 py-4 rounded-xl text-sm font-semibold tracking-wide text-white/90 bg-white/10 hover:bg-white/15 border border-white/20 backdrop-blur-md transition-all"
            >
              <span>Request Technical Briefing</span>
            </a>

            <a
              href="/merchant-login"
              className="inline-flex items-center gap-2 px-5 py-4 rounded-xl text-sm font-semibold text-[#B5F5D8] hover:text-white transition-colors"
            >
              <span>Merchant Sign In</span>
              <ChevronRight className="w-4 h-4" />
            </a>
          </div>

        </div>
      </div>

      {/* Subtle Visual Transition to Next Section */}
      <div className="absolute bottom-0 left-0 right-0 h-28 bg-gradient-to-t from-[#0D1110] to-transparent pointer-events-none" />
    </section>
  )
}
