/** Direct UPI QR initiation only. A URI or browser return is never payment evidence. */
export function buildDirectUpiUri(vpa: string, amountPaise: number, publicReference: string): string {
  if (!/^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+$/.test(vpa)) {
    throw new Error('Invalid receiving UPI ID')
  }
  if (!Number.isSafeInteger(amountPaise) || amountPaise <= 0) {
    throw new Error('Invalid payment amount in paise')
  }
  // Accept only the two server-issued public reference formats, not the
  // private checkout capability, arbitrary user input, or a bank RRN.
  if (!/^(?:D8P[0-9A-F]{32}|DISHA-[0-9A-F]{12})$/.test(publicReference)) {
    throw new Error('Invalid public payment reference')
  }
  const rupees = Math.floor(amountPaise / 100)
  const paise = String(amountPaise % 100).padStart(2, '0')
  const params = new URLSearchParams({
    pa: vpa, am: `${rupees}.${paise}`, cu: 'INR',
    tr: publicReference, tn: publicReference,
  })
  // Do not invent payee names, merchant identifiers, signed QR claims or
  // initiation modes. The receiving bank evidence must confirm exact amount.
  return 'upi://pay?' + params.toString()
}
