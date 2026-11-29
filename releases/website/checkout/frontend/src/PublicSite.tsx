import { useEffect } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Navbar } from './components/navigation/Navbar'
import { Footer } from './components/layout/Footer'
import { Home } from './pages/Home'
import { About } from './pages/About'
import { HowItWorks } from './pages/HowItWorks'
import { PaymentSafety } from './pages/PaymentSafety'
import { CompareAndSave } from './pages/CompareAndSave'
import { Contact } from './pages/Contact'
import { Privacy } from './pages/Privacy'
import { Terms } from './pages/Terms'
import { CookiePreferences } from './pages/CookiePreferences'

function OpenTestCheckout() {
  const checkoutUrl = 'https://checkout.disha8-2.thenitishkr.in/agenticcheckouttest'
  useEffect(() => {
    window.location.replace(checkoutUrl)
  }, [])
  return <a href={checkoutUrl}>Open the ₹1 checkout</a>
}

export default function PublicSite() {
  return (
    <BrowserRouter>
      <div className="disha-body">
        <Navbar />
        <main>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/public-landing" element={<Navigate to="/" replace />} />
            <Route path="/checkout" element={<OpenTestCheckout />} />
            <Route path="/about" element={<About />} />
            <Route path="/why-disha" element={<About />} />
            <Route path="/how-it-works" element={<HowItWorks />} />
            <Route path="/payment-safety" element={<PaymentSafety />} />
            <Route path="/compare-and-save" element={<CompareAndSave />} />
            <Route path="/contact" element={<Contact />} />
            <Route path="/privacy" element={<Privacy />} />
            <Route path="/terms" element={<Terms />} />
            <Route path="/cookie-preferences" element={<CookiePreferences />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
        <Footer />
      </div>
    </BrowserRouter>
  )
}
