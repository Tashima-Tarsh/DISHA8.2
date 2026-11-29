/** Indian rupee & tabular formatting helpers for DISHA 8.2 SaaS. */

export function formatINR(paise: number | null | undefined): string {
  if (paise === null || paise === undefined || Number.isNaN(paise)) return 'Unavailable'
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(paise / 100)
}

export function formatINRCompact(paise: number | null | undefined): string {
  if (paise === null || paise === undefined || Number.isNaN(paise)) return 'Unavailable'
  const rupees = paise / 100
  if (rupees >= 1_00_00_000) return `₹${(rupees / 1_00_00_000).toFixed(2)} Cr`
  if (rupees >= 1_00_000) return `₹${(rupees / 1_00_000).toFixed(2)} L`
  return formatINR(paise)
}

export function formatDateTimeIN(epochSeconds: number | null | undefined): string {
  if (!epochSeconds) return '—'
  return new Date(epochSeconds * 1000).toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  })
}

export function maskMobile(mobile: string | null | undefined): string {
  if (!mobile) return '••••'
  const digits = mobile.replace(/\D/g, '')
  if (digits.length < 4) return '••••'
  return `•••• •••• ${digits.slice(-4)}`
}

export function maskEmail(email: string | null | undefined): string {
  if (!email || !email.includes('@')) return '—'
  const [local, domain] = email.split('@')
  const visible = local.slice(0, 2)
  return `${visible}${'•'.repeat(Math.max(2, local.length - 2))}@${domain}`
}
