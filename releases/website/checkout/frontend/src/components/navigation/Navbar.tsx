import React, { useState, useEffect } from 'react'
import { Menu, X, ArrowUpRight } from 'lucide-react'

interface NavbarProps {
  onToggleAudio?: () => void
  isAudioPlaying?: boolean
}

export const Navbar: React.FC<NavbarProps> = () => {
  const [scrolled, setScrolled] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  useEffect(() => {
    const handleScroll = () => {
      setScrolled(window.scrollY > 20)
    }
    window.addEventListener('scroll', handleScroll, { passive: true })
    return () => window.removeEventListener('scroll', handleScroll)
  }, [])

  return (
    <header
      className={`fixed top-0 left-0 right-0 z-50 transition-all duration-300 ${
        scrolled
          ? 'bg-[#0D1110]/95 backdrop-blur-md border-b border-white/10 py-3.5 shadow-xl'
          : 'bg-gradient-to-b from-[#0D1110]/90 to-transparent py-5'
      }`}
    >
      <div className="max-w-7xl mx-auto px-6 sm:px-8 lg:px-12 flex items-center justify-between">
        {/* Left: Brand Identity (Pure text, no icons, no Hindi, authoritative) */}
        <a href="/" className="flex flex-col text-left group">
          <span className="font-extrabold text-2xl tracking-[-0.03em] text-white font-brand">
            DISHA 8.2
          </span>
          <span className="text-[10px] font-mono tracking-wider uppercase text-[#34D399] font-bold">
            ZERO TOLL FOR MONEY TRANSFER
          </span>
        </a>

        {/* Center: Text-based Refined Editorial Navigation */}
        <nav className="hidden md:flex items-center gap-8 text-[14px] font-medium text-white/80">
          <a
            href="#philosophy"
            className="hover:text-[#34D399] transition-colors py-1"
          >
            Our Philosophy
          </a>
          <a
            href="#platform"
            className="hover:text-[#34D399] transition-colors py-1"
          >
            The Platform
          </a>
          <a
            href="#economics"
            className="hover:text-[#34D399] transition-colors py-1"
          >
            Business Economics
          </a>
          <a
            href="#enterprise"
            className="hover:text-[#34D399] transition-colors py-1"
          >
            Enterprise
          </a>
        </nav>

        {/* Right: Try Live ₹1 Checkout + Merchant Login */}
        <div className="hidden md:flex items-center gap-3">
          <a
            href="https://checkout.disha8-2.thenitishkr.in/agenticcheckouttest"
            className="text-[12px] font-bold text-emerald-300 transition-all py-2 px-4 rounded-full border border-emerald-500/40 bg-emerald-950/60 hover:bg-emerald-900/80 shadow-md flex items-center gap-2 group"
          >
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
            <span>Try Live ₹1 Checkout</span>
          </a>
          <a
            href="/merchant-login"
            className="text-[13px] font-bold text-white transition-colors py-2 px-5 rounded-full border border-[#34D399]/40 bg-[#08785C] hover:bg-[#065440] shadow-md shadow-[#08785C]/30"
          >
            Merchant Login
          </a>
        </div>

        {/* Mobile menu button */}
        <div className="flex md:hidden items-center gap-2">
          <button
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="p-2 rounded-lg bg-white/10 border border-white/20 text-white"
            aria-label="Toggle menu"
          >
            {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {/* Mobile dropdown */}
      {mobileMenuOpen && (
        <div className="md:hidden bg-[#0D1110] border-b border-white/10 px-6 py-5 space-y-4 shadow-2xl text-left">
          <a
            href="#philosophy"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-base font-semibold text-white hover:text-[#34D399]"
          >
            Our Philosophy
          </a>
          <a
            href="#platform"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-base font-semibold text-white hover:text-[#34D399]"
          >
            The Platform
          </a>
          <a
            href="#economics"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-base font-semibold text-white hover:text-[#34D399]"
          >
            Business Economics
          </a>
          <a
            href="#enterprise"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-base font-semibold text-white hover:text-[#34D399]"
          >
            Enterprise
          </a>
          <div className="pt-2 border-t border-white/10 space-y-2">
            <a
              href="https://checkout.disha8-2.thenitishkr.in/agenticcheckouttest"
              onClick={() => setMobileMenuOpen(false)}
              className="block w-full py-2.5 px-4 rounded-xl text-center text-xs font-bold text-emerald-300 border border-emerald-500/40 bg-emerald-950/80"
            >
              Try Live ₹1 Checkout
            </a>
            <a
              href="/merchant-login"
              onClick={() => setMobileMenuOpen(false)}
              className="inline-block w-full text-center py-2.5 px-4 rounded-xl text-sm font-bold bg-[#08785C] text-white"
            >
              Merchant Login
            </a>
          </div>
        </div>
      )}
    </header>
  )
}
