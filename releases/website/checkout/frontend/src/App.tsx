import React from 'react'
import { BrowserRouter, Routes, Route, Outlet, useLocation, Navigate } from 'react-router-dom'
import { ClerkProvider } from '@clerk/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import './styles/disha-saas.css'

import { Home } from './pages/Home'
import { About } from './pages/About'
import { HowItWorks } from './pages/HowItWorks'
import { PaymentSafety } from './pages/PaymentSafety'
import { Checkout } from './pages/Checkout'
import { ReferenceCheckout } from './pages/ReferenceCheckout'
import { Receipt } from './pages/Receipt'
import { MerchantPortal } from './pages/MerchantPortal'
import { AgentPortal } from './pages/AgentPortal'
import { OwnerDashboard } from './pages/OwnerDashboard'
import { CompareAndSave } from './pages/CompareAndSave'
import { Contact } from './pages/Contact'
import { Privacy } from './pages/Privacy'
import { Terms } from './pages/Terms'
import { CookiePreferences } from './pages/CookiePreferences'
import { MerchantLogin } from './pages/MerchantLogin'
import { SuperAdminLogin } from './pages/SuperAdminLogin'
import { Navbar } from './components/navigation/Navbar'
import { Footer } from './components/layout/Footer'
import { ErrorBoundary } from './components/common/ErrorBoundary'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 15_000,
    },
  },
})

const CLERK_PUBLISHABLE_KEY = 'pk_live_Y2xlcmsudGhlbml0aXNoa3IuaW4k'

// Marketing Website Layout with Navigation & Footer
function WebsiteLayout() {
  const location = useLocation()
  return (
    <div className="min-h-screen flex flex-col bg-[#0D1110] text-white">
      <Navbar />
      <main className="flex-grow">
        <Outlet />
      </main>
      {location.pathname !== '/' && <Footer />}
    </div>
  )
}

function App() {
  return (
    <ErrorBoundary>
      <ClerkProvider publishableKey={CLERK_PUBLISHABLE_KEY}>
        <QueryClientProvider client={queryClient}>
          <BrowserRouter>
            <Routes>
              {/* Standalone full-screen login and checkout */}
              <Route path="/login" element={<MerchantLogin />} />
              <Route path="/merchant-login" element={<MerchantLogin />} />
              <Route path="/superadmin-login" element={<SuperAdminLogin />} />
              <Route path="/admin/login" element={<SuperAdminLogin />} />
              <Route path="/agenticcheckouttest" element={<Checkout />} />
              <Route path="/checkout" element={<Checkout />} />
              <Route path="/checkout/order/:orderId" element={<ReferenceCheckout />} />
              <Route path="/checkout/:orderId" element={<Checkout />} />

              {/* SaaS workspace routes (have their own sidebar & header) */}
              <Route path="/merchant-portal" element={<MerchantPortal />} />
              <Route path="/merchant-portal/*" element={<MerchantPortal />} />
              <Route path="/merchant" element={<Navigate to="/merchant-portal" replace />} />
              <Route path="/merchant/*" element={<Navigate to="/merchant-portal" replace />} />

              <Route path="/owner-dashboard" element={<OwnerDashboard />} />
              <Route path="/owner-dashboard/*" element={<OwnerDashboard />} />
              <Route path="/owner" element={<Navigate to="/owner-dashboard" replace />} />
              <Route path="/owner/*" element={<Navigate to="/owner-dashboard" replace />} />

              <Route path="/agent-portal" element={<AgentPortal />} />
              <Route path="/agent-portal/*" element={<AgentPortal />} />

              {/* Standard Marketing Website Layout */}
              <Route element={<WebsiteLayout />}>
                <Route path="/" element={<Home />} />
                <Route path="/about" element={<About />} />
                <Route path="/why-disha" element={<About />} />
                <Route path="/how-it-works" element={<HowItWorks />} />
                <Route path="/payment-safety" element={<PaymentSafety />} />
                <Route path="/receipt/:orderId" element={<Receipt />} />
                <Route path="/receipt" element={<Receipt />} />
                <Route path="/compare-and-save" element={<CompareAndSave />} />
                <Route path="/contact" element={<Contact />} />
                <Route path="/privacy" element={<Privacy />} />
                <Route path="/terms" element={<Terms />} />
                <Route path="/cookie-preferences" element={<CookiePreferences />} />
                {/* Fallback */}
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </QueryClientProvider>
      </ClerkProvider>
    </ErrorBoundary>
  )
}

export default App
