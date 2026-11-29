import React from 'react'
import ReactDOM from 'react-dom/client'
import './index.css'

async function start() {
  const root = ReactDOM.createRoot(document.getElementById('root')!)
  const { default: Site } = import.meta.env.VITE_PUBLIC_LANDING_ONLY === 'true'
    ? await import('./PublicSite')
    : await import('./App')
  root.render(<React.StrictMode><Site /></React.StrictMode>)
}

void start()
