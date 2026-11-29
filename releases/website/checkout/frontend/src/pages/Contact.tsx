import React from 'react'

const supportEmail = 'nitish@thenitishkr.in'

export const Contact: React.FC = () => (
  <section
    className="prism-glass-strong"
    style={{ padding: '4rem 1rem', maxWidth: '800px', margin: '0 auto' }}
  >
    <div className="page-header">
      <h1 style={{ fontSize: 'clamp(2rem, 4vw, 3.75rem)', color: 'var(--disha-ink)' }}>
        Contact DISHA 8.2
      </h1>
      <p style={{ color: 'var(--disha-muted)', lineHeight: 1.75 }}>
        Email us for help with checkout, your merchant account, or a business inquiry.
        Include the order reference when relevant. Keep passwords, UPI PINs and bank
        credentials out of your message.
      </p>
    </div>
    <p><a href={`mailto:${supportEmail}`}>{supportEmail}</a></p>
    <a className="btn-primary" href={`mailto:${supportEmail}?subject=DISHA%208.2%20support`}>
      Open email app
    </a>
  </section>
)
