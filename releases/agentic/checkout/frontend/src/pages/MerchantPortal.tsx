import React, { useState, useEffect, useMemo } from 'react'
import { useUser, useAuth, useClerk, UserButton } from '@clerk/react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { ColumnDef } from '@tanstack/react-table'
import {
  LayoutGrid,
  CreditCard,
  BookOpen,
  Landmark,
  Smartphone,
  Bot,
  LifeBuoy,
  RefreshCw,
  LogOut,
  Menu,
  X,
  Download,
  ExternalLink,
  Copy,
  Check,
  EyeOff,
  Eye,
  ShieldCheck,
  PauseCircle,
  PlayCircle,
  Upload,
} from 'lucide-react'

import { apiRequest } from '../lib/api'
import { formatINR, formatDateTimeIN, maskEmail } from '../lib/format'
import { EChartCard } from '../components/saas/EChartCard'
import { DataTable } from '../components/saas/DataTable'

type MerchantTab = 'overview' | 'payments' | 'ledger' | 'upi' | 'android' | 'agents' | 'support'

interface OverviewData {
  merchant_id: string
  generated_at: number
  total_collections_paise: number
  verified_payments: number
  pending_payments: number
  failed_transactions: number
  reversed_transactions: number
  reconciliation_exceptions: number
  registered_upi_accounts: number
  android_devices: { total: number; online: number; connected: boolean }
  assigned_agents: number
  daily_series: { date: string; amount_paise: number }[]
}

interface OrderRow {
  id: string
  created: number
  amount_minor: number
  status: string
  mode?: string
  expires: number
  settlement?: { state?: string }
}

interface LedgerEntry {
  order_id: string
  timestamp: number
  direction: 'CREDIT' | 'DEBIT'
  amount_paise: number
  running_balance_paise: number
  account_vpa: string
  reference: string
  evidence_status: string
  reconciliation_state: string
}

function merchantApiRequest<T>(path: string, getToken: () => Promise<string | null>, options: RequestInit = {}) {
  return apiRequest<T>('https://merchant.disha8-2.thenitishkr.in/api' + path, getToken, options)
}

interface MailboxSetupAccount {
  id: string
  associated_email?: string | null
  mailbox_connected?: boolean
  mailbox_last_checked_at?: number | null
  mailbox_observation_status?: string | null
}

function MerchantMailboxSetup({ account, getToken, refresh, initiallyOpen = false }: {
  account: MailboxSetupAccount
  getToken: () => Promise<string | null>
  refresh: () => void
  initiallyOpen?: boolean
}) {
  const [email, setEmail] = useState(account.associated_email ?? '')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const base = '/merchant/upi-accounts/' + encodeURIComponent(account.id) + '/email'

  async function action(kind: 'save' | 'authorize' | 'check' | 'disconnect') {
    setBusy(true)
    setMessage('')
    try {
      if (kind === 'save') {
        await merchantApiRequest(base, getToken, { method: 'PUT', body: JSON.stringify({ email }) })
        setMessage('Email association saved.')
      } else if (kind === 'authorize') {
        const result = await merchantApiRequest<{ authorization_url: string }>(base + '/google', getToken, {
          method: 'POST', credentials: 'include',
        })
        window.location.assign(result.authorization_url)
        return
      } else if (kind === 'check') {
        const outcome = await merchantApiRequest<{ bank_alert: string }>(base + '/check', getToken, { method: 'POST' })
        const labels: Record<string, string> = {
          AUTHENTICATED_BANK_ALERT: 'An authenticated bank notification was found.',
          BANK_SENDERS_NOT_CONFIGURED: 'Bank notification senders are not configured.',
          NO_AUTHENTICATED_BANK_ALERT: 'No recent bank notification passed authentication.',
          BANK_ALERT_CHECK_UNAVAILABLE: 'Bank notification authentication is temporarily unavailable.',
        }
        setMessage('Gmail connectivity verified. ' + (labels[outcome.bank_alert] ?? 'Bank notification status unavailable.'))
      } else {
        await merchantApiRequest(base, getToken, { method: 'DELETE' })
        setMessage('Gmail disconnected.')
      }
      refresh()
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Mailbox request failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <details open={initiallyOpen || undefined}>
      <summary className="cursor-pointer underline">{account.associated_email || 'Set up email'}</summary>
      <form onSubmit={event => { event.preventDefault(); void action('save') }} className="mt-2 space-y-2">
        <label className="block">
          Bank notification email
          <input className="block rounded border p-1" type="email" required maxLength={254}
            value={email} onChange={event => setEmail(event.target.value)} />
        </label>
        <div className="flex flex-wrap gap-2">
          <button className="underline" disabled={busy} type="submit">Save email</button>
          <button className="underline" disabled={busy || !account.associated_email} type="button"
            onClick={() => void action('authorize')}>{account.mailbox_connected ? 'Reconnect Gmail' : 'Authorize Gmail'}</button>
          {account.mailbox_connected && <>
            <button className="underline" disabled={busy} type="button" onClick={() => void action('check')}>Check mailbox</button>
            <button className="underline" disabled={busy} type="button" onClick={() => void action('disconnect')}>Disconnect</button>
          </>}
        </div>
        {account.mailbox_last_checked_at && <p>Last mailbox check {new Date(account.mailbox_last_checked_at * 1000).toLocaleString()}</p>}
        {account.mailbox_observation_status && <p>Last observer result: {
          account.mailbox_observation_status === 'AUTHENTICATED_BANK_ALERT' ? 'Authenticated bank notification'
            : account.mailbox_observation_status === 'NO_AUTHENTICATED_BANK_ALERT' ? 'No authenticated notification found'
            : 'Mailbox check needs attention'
        }</p>}
        {message && <p role="status">{message}</p>}
      </form>
    </details>
  )
}

interface UpiAccount {
  id: string
  vpa: string
  holder: string
  bank: string
  last4: string
  state: string
  account_type?: string
}

interface DeviceRow {
  device_id: string
  agent_id: string
  state: string
  last_heartbeat?: number
  app_version?: string
}

interface AgentRow {
  agent_id: string
  vpa: string
  bank: string
  last4: string
  state: string
  expires: number
}

export const MerchantPortal: React.FC = () => {
  const { isLoaded, isSignedIn, user } = useUser()
  const { getToken } = useAuth()
  const { signOut } = useClerk()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const [tab, setTab] = useState<MerchantTab>('overview')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [statusNotice, setStatusNotice] = useState('')

  // Payment Center state
  const [amountInr, setAmountInr] = useState('')
  const [mode, setMode] = useState<'P2P' | 'P2M'>('P2P')
  const [selectedAccountId, setSelectedAccountId] = useState('')
  const [createdCheckoutUrl, setCreatedCheckoutUrl] = useState('')
  const [copiedUrl, setCopiedUrl] = useState(false)

  // UPI registration state
  const [upiId, setUpiId] = useState('')
  const [associatedEmail, setAssociatedEmail] = useState('')
  const [registeredMailbox, setRegisteredMailbox] = useState<(MailboxSetupAccount & { vpa: string }) | null>(null)
  const [registrationBusy, setRegistrationBusy] = useState(false)
  const [accountHolder, setAccountHolder] = useState('')
  const [bankName, setBankName] = useState('')
  const [accountNumber, setAccountNumber] = useState('')
  const [mobile, setMobile] = useState('')
  const [accountType, setAccountType] = useState('MERCHANT')

  // Android Workspace state
  const [redactScreen, setRedactScreen] = useState(true)
  const [agentPaused, setAgentPaused] = useState(false)

  useEffect(() => {
    if (isLoaded && !isSignedIn) {
      navigate('/merchant-login', { replace: true })
    }
  }, [isLoaded, isSignedIn, navigate])

  const enabled = isLoaded && isSignedIn

  const overviewQ = useQuery({
    queryKey: ['merchant-overview'],
    queryFn: () => apiRequest<OverviewData>('/merchant/overview', getToken),
    enabled,
  })

  const ordersQ = useQuery({
    queryKey: ['merchant-orders'],
    queryFn: () => apiRequest<OrderRow[]>('/orders', getToken),
    enabled,
  })

  const ledgerQ = useQuery({
    queryKey: ['merchant-ledger'],
    queryFn: () =>
      apiRequest<{ opening_balance_paise: number; closing_balance_paise: number; entries: LedgerEntry[] }>(
        '/merchant/ledger',
        getToken
      ),
    enabled,
  })

  const accountsQ = useQuery({
    queryKey: ['merchant-accounts'],
    queryFn: () => apiRequest<UpiAccount[]>('/accounts', getToken),
    enabled,
  })

  const devicesQ = useQuery({
    queryKey: ['merchant-devices'],
    queryFn: () => apiRequest<DeviceRow[]>('/android/devices', getToken),
    enabled,
  })

  const agentsQ = useQuery({
    queryKey: ['merchant-agents'],
    queryFn: () => apiRequest<AgentRow[]>('/agents', getToken),
    enabled,
  })

  const upiIntelQ = useQuery({
    queryKey: ['merchant-upi-intel'],
    queryFn: () =>
      apiRequest<{
        summary: {
          attempted_volume_paise: number
          observed_credits_paise: number
          pending_verification_paise: number
          verified_collections_paise: number
          p2p_daily_used_paise: number
          p2p_daily_limit_paise: number
        }
        accounts: (MailboxSetupAccount & {
          vpa: string
          holder: string
          bank: string
          last4: string
          account_type: string
          mcc?: string | null
          health_status: string
          daily_count: number
          daily_volume_paise: number
          success_rate: number
          device_id?: string | null
          worker_status?: string | null
        })[]
        rotation_log: {
          id: string
          upi_id: string
          amount_minor: number
          decision: string
          reason: string
          correlation_id: string
          created: number
        }[]
      }>('/merchant/upi-intelligence', getToken),
    enabled,
  })

  useEffect(() => {
    if (accountsQ.data?.length && !selectedAccountId) {
      setSelectedAccountId(accountsQ.data[0].id)
    }
  }, [accountsQ.data, selectedAccountId])

  const refreshAll = () => {
    queryClient.invalidateQueries()
  }

  const handleCreateCheckout = async (e: React.FormEvent) => {
    e.preventDefault()
    setStatusNotice('')
    const amt = Number(amountInr)
    if (!Number.isSafeInteger(amt) || amt < 1) {
      setStatusNotice('Enter a whole rupee amount (minimum ₹1).')
      return
    }
    try {
      const row = await apiRequest<{ checkout_path: string }>('/orders', getToken, {
        method: 'POST',
        body: JSON.stringify({
          amount_minor: Math.round(amt * 100),
          account_id: selectedAccountId,
          mode,
          shared_amount: true,
        }),
      })
      const url = row.checkout_path.startsWith('http')
        ? row.checkout_path
        : `https://checkout.disha8-2.thenitishkr.in${row.checkout_path}`
      setCreatedCheckoutUrl(url)
      setAmountInr('')
      setStatusNotice(`Checkout link created (${mode}, 120s window).`)
      refreshAll()
    } catch (err: any) {
      setStatusNotice(err?.message || 'Failed to create checkout.')
    }
  }

  const handleAddUpi = async (e: React.FormEvent) => {
    e.preventDefault()
    if (registrationBusy) return
    setRegistrationBusy(true)
    setStatusNotice('')
    try {
      const result = await merchantApiRequest<NonNullable<typeof registeredMailbox>>('/accounts/with-email', getToken, {
        method: 'POST',
        body: JSON.stringify({
          upi_id: upiId,
          account_holder: accountHolder,
          bank_name: bankName,
          receiving_account_number: accountNumber,
          registered_mobile: mobile,
          account_type: accountType,
          associated_email: associatedEmail.trim(),
        }),
      })
      setUpiId('')
      setAccountHolder('')
      setBankName('')
      setAccountNumber('')
      setMobile('')
      setAssociatedEmail('')
      setRegisteredMailbox(result)
      setStatusNotice('UPI account and email saved. Authorize Gmail to connect the observer.')
      refreshAll()
    } catch (err) {
      setStatusNotice(err instanceof Error ? err.message : 'Failed to register UPI account.')
    } finally {
      setRegistrationBusy(false)
    }
  }

  const handleCsvImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setStatusNotice('')
    try {
      await apiRequest('/accounts/import', getToken, {
        method: 'POST',
        headers: { 'Content-Type': 'text/csv' },
        body: await file.text(),
      })
      setStatusNotice('UPI accounts CSV imported.')
      refreshAll()
    } catch (err: any) {
      setStatusNotice(err?.message || 'CSV import failed.')
    }
  }

  const exportOrdersCsv = () => {
    const rows = ordersQ.data || []
    const csv =
      'order_id,amount_paise,mode,status,created\n' +
      rows.map((r) => [r.id, r.amount_minor, r.mode || 'P2P', r.settlement?.state || r.status, r.created].join(',')).join('\n')
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
    const a = document.createElement('a')
    a.href = url
    a.download = 'disha8-2-merchant-orders.csv'
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  const orderColumns = useMemo<ColumnDef<OrderRow>[]>(
    () => [
      {
        accessorKey: 'id',
        header: 'Order Reference',
        cell: ({ row }) => <span className="font-mono text-[11px]">{row.original.id.slice(0, 16)}…</span>,
      },
      {
        accessorKey: 'created',
        header: 'Timestamp',
        cell: ({ row }) => <span className="text-[#525B58]">{formatDateTimeIN(row.original.created)}</span>,
      },
      {
        accessorKey: 'mode',
        header: 'Rail',
        cell: ({ row }) => (
          <span className="px-2 py-0.5 rounded bg-[#FAF8F4] border border-[#E5E0D5] text-[11px] font-semibold">
            {row.original.mode || 'P2P'}
          </span>
        ),
      },
      {
        accessorKey: 'amount_minor',
        header: 'Amount',
        cell: ({ row }) => <span className="font-bold">{formatINR(row.original.amount_minor)}</span>,
      },
      {
        id: 'verification',
        header: 'Verification Status',
        cell: ({ row }) => {
          const st = row.original.settlement?.state || row.original.status
          const isVerified = st === 'VERIFIED' || st === 'SETTLED'
          return (
            <span
              className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                isVerified
                  ? 'bg-[#ECFDF5] text-[#065F46] border border-[#065F46]/20'
                  : 'bg-[#FEF3C7] text-[#B45309]'
              }`}
            >
              {st}
            </span>
          )
        },
      },
      {
        id: 'checkout',
        header: 'Session',
        cell: ({ row }) => (
          <a
            href={`https://checkout.disha8-2.thenitishkr.in/checkout/${encodeURIComponent(row.original.id)}`}
            target="_blank"
            rel="noreferrer"
            className="text-[#065F46] font-semibold hover:underline"
          >
            Open ↗
          </a>
        ),
      },
    ],
    []
  )

  const ledgerColumns = useMemo<ColumnDef<LedgerEntry>[]>(
    () => [
      {
        accessorKey: 'reference',
        header: 'Reference',
        cell: ({ row }) => <span className="font-mono text-[11px]">{row.original.reference}</span>,
      },
      {
        accessorKey: 'timestamp',
        header: 'Timestamp',
        cell: ({ row }) => <span className="text-[#525B58]">{formatDateTimeIN(row.original.timestamp)}</span>,
      },
      {
        accessorKey: 'account_vpa',
        header: 'UPI Account',
        cell: ({ row }) => <span className="font-mono text-[11px]">{row.original.account_vpa}</span>,
      },
      {
        accessorKey: 'direction',
        header: 'Direction',
        cell: ({ row }) => (
          <span
            className={`px-2 py-0.5 rounded text-[10px] font-bold ${
              row.original.direction === 'CREDIT'
                ? 'bg-[#ECFDF5] text-[#065F46]'
                : 'bg-[#FFE4E6] text-[#BE123C]'
            }`}
          >
            {row.original.direction}
          </span>
        ),
      },
      {
        accessorKey: 'amount_paise',
        header: 'Amount',
        cell: ({ row }) => <span className="font-bold">{formatINR(row.original.amount_paise)}</span>,
      },
      {
        accessorKey: 'running_balance_paise',
        header: 'Running Balance',
        cell: ({ row }) => <span className="font-semibold">{formatINR(row.original.running_balance_paise)}</span>,
      },
      {
        accessorKey: 'reconciliation_state',
        header: 'Reconciliation',
        cell: ({ row }) => <span className="text-[11px] font-medium">{row.original.reconciliation_state}</span>,
      },
    ],
    []
  )

  if (!isLoaded || !isSignedIn) {
    return (
      <div className="disha-saas-root flex items-center justify-center">
        <div className="text-sm font-medium text-[#065F46]">Loading DISHA 8.2 Merchant Workspace…</div>
      </div>
    )
  }

  const navItems: { id: MerchantTab; label: string; icon: React.ReactNode }[] = [
    { id: 'overview', label: 'Financial Overview', icon: <LayoutGrid className="w-4 h-4" /> },
    { id: 'payments', label: 'Payment Center', icon: <CreditCard className="w-4 h-4" /> },
    { id: 'ledger', label: 'Merchant Ledger', icon: <BookOpen className="w-4 h-4" /> },
    { id: 'upi', label: 'UPI Accounts', icon: <Landmark className="w-4 h-4" /> },
    { id: 'android', label: 'Android Workspace', icon: <Smartphone className="w-4 h-4" /> },
    { id: 'agents', label: 'Agent Workspace', icon: <Bot className="w-4 h-4" /> },
    { id: 'support', label: 'Support & Account', icon: <LifeBuoy className="w-4 h-4" /> },
  ]

  const ov = overviewQ.data
  const chartOption = {
    tooltip: { trigger: 'axis' as const },
    grid: { left: 48, right: 20, top: 20, bottom: 28 },
    xAxis: {
      type: 'category' as const,
      data: ov?.daily_series?.length ? ov.daily_series.map((d) => d.date) : ['No verified days'],
      axisLine: { lineStyle: { color: '#E5E0D5' } },
      axisLabel: { color: '#525B58', fontSize: 11 },
    },
    yAxis: {
      type: 'value' as const,
      splitLine: { lineStyle: { color: '#F3EFE6' } },
      axisLabel: { color: '#525B58', fontSize: 11 },
    },
    series: [
      {
        name: 'Verified Collections (₹)',
        type: 'bar',
        data: ov?.daily_series?.length ? ov.daily_series.map((d) => d.amount_paise / 100) : [0],
        itemStyle: { color: '#065F46', borderRadius: [6, 6, 0, 0] },
      },
    ],
  }

  const userEmail = user?.primaryEmailAddress?.emailAddress || ''
  const userName = user?.fullName || userEmail.split('@')[0] || 'Merchant'

  return (
    <div className="disha-saas-root flex">
      {sidebarOpen && (
        <div className="fixed inset-0 bg-black/25 z-30 lg:hidden" onClick={() => setSidebarOpen(false)} />
      )}

      {/* Warm Pearl Sidebar */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-[264px] bg-white border-r border-[#E5E0D5] flex flex-col justify-between transition-transform duration-200 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        <div>
          <div className="p-5 border-b border-[#E5E0D5] flex items-center justify-between">
            <a href="/" className="block">
              <div className="disha-saas-heading text-lg font-extrabold text-[#1C2120]">DISHA 8.2</div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#065F46]">
                Merchant Workspace
              </div>
            </a>
            <button type="button" onClick={() => setSidebarOpen(false)} className="lg:hidden text-[#525B58]">
              <X className="w-5 h-5" />
            </button>
          </div>

          <div className="p-4">
            <div className="p-3 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
              <div className="text-xs font-bold text-[#1C2120] truncate">{userName}</div>
              <div className="text-[11px] text-[#525B58] truncate">{userEmail}</div>
            </div>
          </div>

          <nav className="px-3 space-y-1">
            {navItems.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setTab(item.id)
                  setSidebarOpen(false)
                }}
                className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-all ${
                  tab === item.id
                    ? 'bg-[#ECFDF5] text-[#065F46] border border-[#065F46]/20'
                    : 'text-[#525B58] hover:text-[#1C2120] hover:bg-[#FAF8F4]'
                }`}
              >
                {item.icon}
                <span>{item.label}</span>
              </button>
            ))}
          </nav>
        </div>

        <div className="p-4 border-t border-[#E5E0D5] space-y-1.5">
          <a
            href="/"
            className="w-full flex items-center justify-between px-3 py-2 rounded-lg text-xs text-[#525B58] hover:text-[#1C2120] hover:bg-[#FAF8F4]"
          >
            <span>Public Website</span>
            <ExternalLink className="w-3.5 h-3.5" />
          </a>
          <button
            type="button"
            onClick={() => signOut({ redirectUrl: '/merchant-login' })}
            className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-[#BE123C] hover:bg-[#FFE4E6]/60"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Sign Out</span>
          </button>
        </div>
      </aside>

      {/* Main */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 border-b border-[#E5E0D5] bg-white/85 backdrop-blur-md px-4 sm:px-8 flex items-center justify-between sticky top-0 z-20">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-2 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5]"
            >
              <Menu className="w-5 h-5" />
            </button>
            <h1 className="disha-saas-heading text-base sm:text-lg font-bold text-[#1C2120]">
              {navItems.find((n) => n.id === tab)?.label}
            </h1>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={refreshAll}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#FAF8F4] hover:bg-[#F3EFE6] border border-[#E5E0D5] text-[#1C2120]"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Refresh</span>
            </button>
            <UserButton />
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-8 max-w-6xl w-full mx-auto space-y-6">
          {statusNotice && (
            <div className="p-3.5 rounded-xl bg-[#ECFDF5] border border-[#065F46]/25 text-xs font-medium text-[#065F46]">
              {statusNotice}
            </div>
          )}

          {/* 1. FINANCIAL OVERVIEW */}
          {tab === 'overview' && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="disha-card-champagne p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">
                    Verified Collections
                  </div>
                  <div className="disha-tabular text-2xl font-extrabold text-[#1C2120] mt-2">
                    {ov ? formatINR(ov.total_collections_paise) : overviewQ.isError ? 'Unavailable' : '—'}
                  </div>
                  <div className="text-xs text-[#065F46] mt-1">
                    {ov ? `${ov.verified_payments} verified payments` : 'Authoritative settlement total'}
                  </div>
                </div>

                <div className="disha-card p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">
                    Pending / Exceptions
                  </div>
                  <div className="disha-tabular text-2xl font-extrabold text-[#1C2120] mt-2">
                    {ov ? `${ov.pending_payments} / ${ov.reconciliation_exceptions}` : 'Unavailable'}
                  </div>
                  <div className="text-xs text-[#525B58] mt-1">
                    {ov ? `${ov.failed_transactions} failed · ${ov.reversed_transactions} reversed` : 'Awaiting API'}
                  </div>
                </div>

                <div className="disha-card p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">
                    Registered UPIs
                  </div>
                  <div className="disha-tabular text-2xl font-extrabold text-[#1C2120] mt-2">
                    {ov ? ov.registered_upi_accounts : 'Unavailable'}
                  </div>
                  <div className="text-xs text-[#525B58] mt-1">
                    {ov ? `${ov.assigned_agents} assigned agents` : 'Account inventory'}
                  </div>
                </div>

                <div className="disha-card p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">
                    Android Connectivity
                  </div>
                  <div className="disha-tabular text-2xl font-extrabold text-[#065F46] mt-2">
                    {ov ? `${ov.android_devices.online}/${ov.android_devices.total} Online` : 'Unavailable'}
                  </div>
                  <div className="text-xs text-[#525B58] mt-1">Real device heartbeat telemetry</div>
                </div>
              </div>

              <div className="disha-card p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">
                      Daily Verified Collection Performance
                    </h2>
                    <p className="text-xs text-[#525B58]">Derived strictly from verified settlement records.</p>
                  </div>
                  <button
                    type="button"
                    onClick={exportOrdersCsv}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#FAF8F4] border border-[#E5E0D5] hover:bg-[#F3EFE6]"
                  >
                    <Download className="w-3.5 h-3.5" />
                    Export Report
                  </button>
                </div>
                <EChartCard option={chartOption} height={240} />
              </div>
            </div>
          )}

          {/* 2. PAYMENT CENTER */}
          {tab === 'payments' && (
            <div className="space-y-6">
              <div className="disha-card p-6 max-w-2xl space-y-4">
                <div>
                  <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">
                    Create Checkout Session (120s Max Window)
                  </h2>
                  <p className="text-xs text-[#525B58]">
                    P2P rotates across registered UPIs (₹70,000/day cap). P2M uses a fixed merchant UPI.
                  </p>
                </div>
                <form onSubmit={handleCreateCheckout} className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <input
                    type="number"
                    min="1"
                    step="1"
                    required
                    value={amountInr}
                    onChange={(e) => setAmountInr(e.target.value)}
                    placeholder="Amount (INR)"
                    className="px-3.5 py-2.5 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs"
                  />
                  <select
                    value={mode}
                    onChange={(e) => setMode(e.target.value as 'P2P' | 'P2M')}
                    className="px-3.5 py-2.5 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs"
                  >
                    <option value="P2P">P2P (Rotating UPI)</option>
                    <option value="P2M">P2M (Fixed UPI)</option>
                  </select>
                  <select
                    required
                    value={selectedAccountId}
                    onChange={(e) => setSelectedAccountId(e.target.value)}
                    className="px-3.5 py-2.5 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs"
                  >
                    {(accountsQ.data || []).length === 0 ? (
                      <option value="">Register a UPI account first</option>
                    ) : (
                      (accountsQ.data || []).map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.vpa}
                        </option>
                      ))
                    )}
                  </select>
                  <button
                    type="submit"
                    className="sm:col-span-3 py-2.5 rounded-lg text-xs font-bold bg-[#065F46] hover:bg-[#08785C] text-white"
                  >
                    Generate Payment Link
                  </button>
                </form>

                {createdCheckoutUrl && (
                  <div className="p-3 rounded-lg bg-[#ECFDF5] border border-[#065F46]/25 flex items-center justify-between gap-2">
                    <a
                      href={createdCheckoutUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="text-xs font-mono text-[#065F46] underline truncate"
                    >
                      {createdCheckoutUrl}
                    </a>
                    <button
                      type="button"
                      onClick={() => {
                        navigator.clipboard.writeText(createdCheckoutUrl)
                        setCopiedUrl(true)
                        setTimeout(() => setCopiedUrl(false), 2000)
                      }}
                      className="p-1.5 rounded bg-white border border-[#E5E0D5]"
                    >
                      {copiedUrl ? <Check className="w-3.5 h-3.5 text-[#065F46]" /> : <Copy className="w-3.5 h-3.5" />}
                    </button>
                  </div>
                )}
              </div>

              <div className="disha-card p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="disha-saas-heading text-base font-bold text-[#1C2120]">Transaction History</h3>
                    <p className="text-xs text-[#525B58]">
                      Observation status is tracked separately from authoritative financial verification.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={exportOrdersCsv}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#FAF8F4] border border-[#E5E0D5]"
                  >
                    <Download className="w-3.5 h-3.5" />
                    CSV
                  </button>
                </div>
                <DataTable
                  data={ordersQ.data || []}
                  columns={orderColumns}
                  searchPlaceholder="Search order ID..."
                  emptyMessage={ordersQ.isError ? 'Backend orders unavailable.' : 'No checkout sessions yet.'}
                />
              </div>
            </div>
          )}

          {/* 3. MERCHANT LEDGER */}
          {tab === 'ledger' && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="disha-card p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">
                    Opening Balance
                  </div>
                  <div className="disha-tabular text-2xl font-extrabold text-[#1C2120] mt-1">
                    {ledgerQ.data ? formatINR(ledgerQ.data.opening_balance_paise) : 'Unavailable'}
                  </div>
                </div>
                <div className="disha-card-champagne p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">
                    Closing Verified Balance
                  </div>
                  <div className="disha-tabular text-2xl font-extrabold text-[#065F46] mt-1">
                    {ledgerQ.data ? formatINR(ledgerQ.data.closing_balance_paise) : 'Unavailable'}
                  </div>
                </div>
              </div>

              <div className="disha-card p-6">
                <DataTable
                  data={ledgerQ.data?.entries || []}
                  columns={ledgerColumns}
                  searchPlaceholder="Search reference or VPA..."
                  emptyMessage="No authoritative ledger entries recorded."
                />
              </div>
            </div>
          )}

          {/* 4. UPI ACCOUNT INTELLIGENCE */}
          {tab === 'upi' && (
            <div className="space-y-6">
              {/* Separated Volume Strip */}
              {upiIntelQ.data && (
                <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
                  <div className="disha-card p-4">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[#525B58]">Attempted</div>
                    <div className="disha-tabular text-lg font-bold mt-1">{formatINR(upiIntelQ.data.summary.attempted_volume_paise)}</div>
                  </div>
                  <div className="disha-card p-4">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[#525B58]">Observed Credits</div>
                    <div className="disha-tabular text-lg font-bold mt-1">{formatINR(upiIntelQ.data.summary.observed_credits_paise)}</div>
                  </div>
                  <div className="disha-card p-4">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[#B45309]">Pending Verify</div>
                    <div className="disha-tabular text-lg font-bold text-[#B45309] mt-1">{formatINR(upiIntelQ.data.summary.pending_verification_paise)}</div>
                  </div>
                  <div className="disha-card-champagne p-4">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[#065F46]">Verified</div>
                    <div className="disha-tabular text-lg font-extrabold text-[#065F46] mt-1">{formatINR(upiIntelQ.data.summary.verified_collections_paise)}</div>
                  </div>
                  <div className="disha-card p-4 col-span-2 lg:col-span-1">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-[#525B58]">P2P Daily Cap</div>
                    <div className="disha-tabular text-sm font-bold mt-1">
                      {formatINR(upiIntelQ.data.summary.p2p_daily_used_paise)} / {formatINR(upiIntelQ.data.summary.p2p_daily_limit_paise)}
                    </div>
                  </div>
                </div>
              )}

              <div className="disha-card p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">UPI Account Registry & Health</h2>
                  <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#FAF8F4] border border-[#E5E0D5] cursor-pointer hover:bg-[#F3EFE6]">
                    <Upload className="w-3.5 h-3.5" />
                    <span>Import CSV / XLSX</span>
                    <input type="file" accept=".csv,.xlsx,text/csv" onChange={handleCsvImport} className="hidden" />
                  </label>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs disha-tabular">
                    <thead className="border-b border-[#E5E0D5] text-[#525B58]">
                      <tr>
                        <th className="py-2.5 pr-4">UPI ID</th>
                        <th className="py-2.5 pr-4">Associated Email ID</th>
                        <th className="py-2.5 pr-4">Holder / Bank</th>
                        <th className="py-2.5 pr-4">Type</th>
                        <th className="py-2.5 pr-4">Health</th>
                        <th className="py-2.5 pr-4">Daily Txns / Vol</th>
                        <th className="py-2.5 pr-4">Success</th>
                        <th className="py-2.5">Device / Worker</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E5E0D5]/70">
                      {(upiIntelQ.data?.accounts || []).length === 0 && (accountsQ.data || []).length === 0 ? (
                        <tr>
                          <td colSpan={8} className="py-6 text-center text-[#525B58]">
                            No UPI accounts registered.
                          </td>
                        </tr>
                      ) : (
                        (upiIntelQ.data?.accounts || []).map((a) => (
                          <tr key={a.id}>
                            <td className="py-3 pr-4 font-mono">{a.vpa}</td>
                            <td className="py-3 pr-4">
                              <MerchantMailboxSetup account={a} getToken={getToken} refresh={() => { void upiIntelQ.refetch() }} />
                            </td>
                            <td className="py-3 pr-4">{a.holder} · {a.bank} (••••{a.last4})</td>
                            <td className="py-3 pr-4">{a.account_type}{a.mcc ? ` · ${a.mcc}` : ''}</td>
                            <td className="py-3 pr-4">
                              <span
                                className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                  a.health_status === 'HEALTHY'
                                    ? 'bg-[#ECFDF5] text-[#065F46]'
                                    : 'bg-[#FEF3C7] text-[#B45309]'
                                }`}
                              >
                                {a.health_status}
                              </span>
                            </td>
                            <td className="py-3 pr-4">{a.daily_count} · {formatINR(a.daily_volume_paise)}</td>
                            <td className="py-3 pr-4">{Math.round(a.success_rate * 100)}%</td>
                            <td className="py-3 font-mono text-[11px]">{a.device_id ? `${a.device_id} (${a.worker_status})` : 'Unassigned'}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Routing Audit History */}
              <div className="disha-card p-6 space-y-3">
                <h3 className="disha-saas-heading text-base font-bold text-[#1C2120]">Routing Audit Log</h3>
                {(upiIntelQ.data?.rotation_log || []).length === 0 ? (
                  <p className="text-xs text-[#525B58]">No routing decisions recorded yet.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs disha-tabular">
                      <thead className="border-b border-[#E5E0D5] text-[#525B58]">
                        <tr>
                          <th className="py-2 pr-4">Time</th>
                          <th className="py-2 pr-4">UPI ID</th>
                          <th className="py-2 pr-4">Amount</th>
                          <th className="py-2 pr-4">Decision</th>
                          <th className="py-2">Reason</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E5E0D5]/70">
                        {upiIntelQ.data!.rotation_log.slice(0, 20).map((r) => (
                          <tr key={r.id}>
                            <td className="py-2 pr-4 text-[#525B58]">{formatDateTimeIN(r.created)}</td>
                            <td className="py-2 pr-4 font-mono">{r.upi_id}</td>
                            <td className="py-2 pr-4 font-semibold">{formatINR(r.amount_minor)}</td>
                            <td className="py-2 pr-4 font-bold">{r.decision}</td>
                            <td className="py-2 text-[#525B58]">{r.reason}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="disha-card p-6 max-w-2xl space-y-4">
                <h3 className="disha-saas-heading text-base font-bold text-[#1C2120]">Register New UPI Account</h3>
                <form onSubmit={handleAddUpi} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <input
                    required
                    value={upiId}
                    onChange={(e) => setUpiId(e.target.value)}
                    placeholder="UPI ID (e.g. store@okbank)"
                    className="px-3.5 py-2.5 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs"
                  />
                  <input
                    required
                    value={accountHolder}
                    onChange={(e) => setAccountHolder(e.target.value)}
                    placeholder="Account Holder Name"
                    className="px-3.5 py-2.5 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs"
                  />
                  <input
                    required
                    value={bankName}
                    onChange={(e) => setBankName(e.target.value)}
                    placeholder="Bank Name"
                    className="px-3.5 py-2.5 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs"
                  />
                  <input
                    required
                    inputMode="numeric"
                    value={accountNumber}
                    onChange={(e) => setAccountNumber(e.target.value)}
                    placeholder="Bank Account Number"
                    className="px-3.5 py-2.5 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs"
                  />
                  <input
                    required
                    inputMode="numeric"
                    value={mobile}
                    onChange={(e) => setMobile(e.target.value)}
                    placeholder="Registered Mobile"
                    className="px-3.5 py-2.5 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs"
                  />
                  <select
                    value={accountType}
                    onChange={(e) => setAccountType(e.target.value)}
                    className="px-3.5 py-2.5 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs"
                  >
                    <option value="MERCHANT">MERCHANT</option>
                    <option value="PERSONAL">PERSONAL</option>
                  </select>
                  <label className="sm:col-span-2 grid gap-1 text-xs font-semibold">
                    Associated Email ID (required)
                    <input required type="email" maxLength={254} value={associatedEmail}
                      onChange={event => setAssociatedEmail(event.target.value)}
                      className="px-3.5 py-2.5 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5]"
                      aria-describedby="upi-registration-email-help" />
                    <span id="upi-registration-email-help" className="font-normal">Bank notification email linked to this UPI account</span>
                  </label>
                  <fieldset className="sm:col-span-2 rounded-lg border border-[#E5E0D5] p-3 text-xs">
                    <legend className="px-1 font-semibold">Email Observer Configuration</legend>
                    <dl className="grid grid-cols-2 gap-2">
                      <dt>Email provider</dt><dd>Gmail</dd>
                      <dt>OAuth authorization</dt><dd>Not connected</dd>
                      <dt>DKIM / SPF / DMARC</dt><dd>Not verified</dd>
                      <dt>Observer status</dt><dd>Not configured</dd>
                    </dl>
                  </fieldset>
                  <button
                    type="submit"
                    disabled={registrationBusy}
                    className="sm:col-span-2 py-2.5 rounded-lg text-xs font-bold bg-[#065F46] hover:bg-[#08785C] text-white"
                  >
                    Register UPI Account &amp; Configure Email
                  </button>
                </form>
                {registeredMailbox && (
                  <div className="rounded-lg border border-[#E5E0D5] p-3 text-xs space-y-2">
                    <p className="font-semibold">Authorize Gmail for {registeredMailbox.vpa}</p>
                    <MerchantMailboxSetup key={registeredMailbox.id}
                      account={upiIntelQ.data?.accounts.find(a => a.id === registeredMailbox.id) ?? registeredMailbox}
                      getToken={getToken} refresh={refreshAll} initiallyOpen />
                  </div>
                )}
              </div>
            </div>
          )}

          {/* 5. ANDROID MOBILE WORKSPACE */}
          {tab === 'android' && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              <div className="lg:col-span-5 disha-card p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">Authorized Device Viewport</h2>
                    <p className="text-[11px] text-[#525B58]">
                      Owner handles Google login, SIM/eSIM & UPI PIN directly.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setRedactScreen((v) => !v)}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold bg-[#FAF8F4] border border-[#E5E0D5]"
                  >
                    {redactScreen ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
                    {redactScreen ? 'Resume View' : 'Pause / Redact'}
                  </button>
                </div>

                <div className="aspect-[9/16] max-h-[460px] mx-auto rounded-2xl border-2 border-[#1C2120] bg-[#FAF8F4] flex flex-col items-center justify-center p-6 text-center">
                  {redactScreen ? (
                    <>
                      <ShieldCheck className="w-8 h-8 text-[#065F46] mb-2" />
                      <div className="text-xs font-bold text-[#1C2120]">Stream Paused / Redacted</div>
                      <p className="text-[11px] text-[#525B58] mt-1">
                        Screen capture is masked during sensitive authentication, SIM verification, and payment authorization.
                      </p>
                    </>
                  ) : (
                    <>
                      <Smartphone className="w-8 h-8 text-[#525B58] mb-2" />
                      <div className="text-xs font-bold text-[#1C2120]">No Active WebSocket Stream</div>
                      <p className="text-[11px] text-[#525B58] mt-1">
                        Start <code className="font-mono">recovery-agent/host_agent.py</code> on the Windows host to attach live ADB/scrcpy display.
                      </p>
                    </>
                  )}
                </div>
              </div>

              <div className="lg:col-span-7 disha-card p-6 space-y-4">
                <h3 className="disha-saas-heading text-base font-bold text-[#1C2120]">Device Telemetry & Inventory</h3>
                <div className="text-xs text-[#525B58] bg-[#FAF8F4] border border-[#E5E0D5] rounded-lg p-3">
                  Owner Email: <strong>{maskEmail(userEmail)}</strong> · Inventory records do not prove live Play Store installation until the device reports heartbeat.
                </div>
                {(devicesQ.data || []).length === 0 ? (
                  <p className="text-xs text-[#525B58] py-8 text-center">No Android devices enrolled for this merchant.</p>
                ) : (
                  <div className="space-y-3">
                    {(devicesQ.data || []).map((d) => (
                      <div key={d.device_id} className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] flex items-center justify-between">
                        <div>
                          <div className="font-mono text-xs font-bold text-[#1C2120]">{d.device_id}</div>
                          <div className="text-[11px] text-[#525B58] mt-0.5">
                            Agent: {d.agent_id} · Last heartbeat: {formatDateTimeIN(d.last_heartbeat)} · App: {d.app_version || 'Unavailable'}
                          </div>
                        </div>
                        <span
                          className={`px-2.5 py-1 rounded-full text-[10px] font-bold ${
                            d.state === 'ONLINE' ? 'bg-[#ECFDF5] text-[#065F46]' : 'bg-[#FEF3C7] text-[#B45309]'
                          }`}
                        >
                          {d.state}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* 6. MERCHANT AGENT WORKSPACE */}
          {tab === 'agents' && (
            <div className="disha-card p-6 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">Assigned Observation Agents</h2>
                  <p className="text-xs text-[#525B58]">
                    Agents observe authorized notifications only; they never initiate payments or read credentials.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setAgentPaused((p) => !p)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#FAF8F4] border border-[#E5E0D5]"
                >
                  {agentPaused ? <PlayCircle className="w-4 h-4 text-[#065F46]" /> : <PauseCircle className="w-4 h-4 text-[#B45309]" />}
                  {agentPaused ? 'Resume Observation' : 'Pause Observation'}
                </button>
              </div>
              {(agentsQ.data || []).length === 0 ? (
                <p className="text-xs text-[#525B58] py-8 text-center">No active agent sessions assigned.</p>
              ) : (
                <div className="space-y-2">
                  {(agentsQ.data || []).map((ag) => (
                    <div key={ag.agent_id} className="p-3.5 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] flex justify-between text-xs">
                      <div>
                        <span className="font-mono font-bold">{ag.agent_id}</span> · {ag.vpa} ({ag.bank})
                      </div>
                      <span className="font-semibold text-[#065F46]">{agentPaused ? 'PAUSED_BY_MERCHANT' : ag.state}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* 7. SUPPORT */}
          {tab === 'support' && (
            <div className="disha-card p-6 max-w-2xl space-y-4">
              <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">Account & Support</h2>
              <div className="space-y-2.5 text-xs">
                <div className="p-3 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] flex justify-between">
                  <span className="text-[#525B58]">Merchant Account</span>
                  <span className="font-semibold">{userName} ({userEmail})</span>
                </div>
                <div className="p-3 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] flex justify-between">
                  <span className="text-[#525B58]">Authentication</span>
                  <span className="font-semibold text-[#065F46]">Clerk Verified SSO</span>
                </div>
                <div className="p-3 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] flex justify-between">
                  <span className="text-[#525B58]">Operational Policy</span>
                  <span className="font-semibold">Non-custodial · Fail-closed settlement</span>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}
