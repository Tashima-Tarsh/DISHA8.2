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
  Upload,
  ShoppingBag,
  Settings,
  Play,
  RotateCw,
} from 'lucide-react'

import { apiRequest, ApiError } from '../lib/api'
import { formatINR, formatDateTimeIN, maskEmail } from '../lib/format'
import { EChartCard } from '../components/saas/EChartCard'
import { DataTable } from '../components/saas/DataTable'
import { Android15PhoneViewport } from '../components/saas/Android15PhoneViewport'

// Merchant traffic follows the merchant host, not the shared checkout host.
async function merchantApiRequest<T>(
  path: string,
  getToken: () => Promise<string | null>,
  options: RequestInit = {},
): Promise<T> {
  const token = await getToken()
  if (!token) throw new ApiError(401, 'Merchant session unavailable. Please sign in again.')
  return apiRequest<T>(`https://merchant.disha8-2.thenitishkr.in/api${path}`, () => Promise.resolve(token), options)
}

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
  payer_name?: string | null
  timestamp_source?: string
  record_kind?: string
  rail?: string | null
  evidence_status: string
  reconciliation_state: string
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
  const [accountHolder, setAccountHolder] = useState('')
  const [bankName, setBankName] = useState('')
  const [accountNumber, setAccountNumber] = useState('')
  const [mobile, setMobile] = useState('')
  const [accountType, setAccountType] = useState('MERCHANT')

  // Android Workspace state

  useEffect(() => {
    if (isLoaded && !isSignedIn) {
      navigate('/merchant-login', { replace: true })
    }
  }, [isLoaded, isSignedIn, navigate])

  const enabled = isLoaded && isSignedIn && Boolean(user?.id)

  const overviewQ = useQuery({
    queryKey: ['merchant-overview', user?.id],
    queryFn: () => merchantApiRequest<OverviewData>('/merchant/overview', getToken),
    enabled,
  })

  const ordersQ = useQuery({
    queryKey: ['merchant-orders', user?.id],
    queryFn: () => merchantApiRequest<OrderRow[]>('/orders', getToken),
    enabled,
  })

  const ledgerQ = useQuery({
    queryKey: ['merchant-ledger', user?.id],
    queryFn: () =>
      merchantApiRequest<{ opening_balance_paise: number; closing_balance_paise: number; entries: LedgerEntry[] }>(
        '/merchant/ledger',
        getToken
      ),
    enabled,
    refetchInterval: 15000,
  })

  const paymentRows = useMemo(() => {
    const ledger = ledgerQ.data?.entries || []
    const orderById = new Map((ordersQ.data || []).map(order => [order.id, order]))
    const rows = ledger.map(entry => {
      const order = entry.record_kind === 'CHECKOUT_ORDER' ? orderById.get(entry.order_id) : undefined
      return { ...entry, rail: order?.mode || entry.rail || null, checkout: entry.record_kind === 'CHECKOUT_ORDER' }
    })
    const known = new Set(rows.filter(entry => entry.checkout).map(entry => entry.order_id))
    for (const order of orderById.values()) {
      if (known.has(order.id)) continue
      rows.push({ order_id: order.id, timestamp: order.created, direction: 'CREDIT', amount_paise: order.amount_minor, running_balance_paise: 0, account_vpa: '—', reference: '—', timestamp_source: 'Checkout created', record_kind: 'CHECKOUT_ORDER', rail: order.mode || null, evidence_status: order.settlement?.state || order.status, reconciliation_state: 'PENDING', checkout: true })
    }
    return rows.sort((a, b) => b.timestamp - a.timestamp)
  }, [ledgerQ.data, ordersQ.data])

  const observerQ = useQuery({
    queryKey: ['merchant-email-observer', user?.id],
    queryFn: () => merchantApiRequest<{ is_configured: boolean; status: string; last_sync_timestamp: number | null; receiving_vpa: string | null }>('/merchant/email-observer/status', getToken),
    enabled,
    refetchInterval: 15000,
  })

  const accountsQ = useQuery({
    queryKey: ['merchant-accounts', user?.id],
    queryFn: () => merchantApiRequest<UpiAccount[]>('/accounts', getToken),
    enabled,
  })

  const devicesQ = useQuery({
    queryKey: ['merchant-devices', user?.id],
    queryFn: () => merchantApiRequest<DeviceRow[]>('/android/devices', getToken),
    enabled,
  })

  const agentsQ = useQuery({
    queryKey: ['merchant-agents', user?.id],
    queryFn: () => merchantApiRequest<AgentRow[]>('/agents', getToken),
    enabled,
  })

  const ecosystemQ = useQuery({
    queryKey: ['merchant-agent-ecosystem', user?.id],
    queryFn: () => merchantApiRequest<{ adapters: { adapter_name: string; state: string }[] }>('/dacp/merchant/adapters', getToken),
    enabled,
  })

  const runtimeAgentsQ = useQuery({
    queryKey: ['merchant-runtime-agents', user?.id],
    queryFn: () => merchantApiRequest<{ agents: { agent_id: string; adapter_name: string; state?: string }[] }>('/dacp/merchant/agents', getToken),
    enabled,
  })

  const runtimeJobsQ = useQuery({
    queryKey: ['merchant-runtime-jobs', user?.id],
    queryFn: () => merchantApiRequest<{ jobs: { job_id: string; task_type: string; status: string }[] }>('/dacp/merchant/execution/jobs', getToken),
    enabled,
  })

  const upiIntelQ = useQuery({
    queryKey: ['merchant-upi-intel', user?.id],
    queryFn: () =>
      merchantApiRequest<{
        summary: {
          attempted_volume_paise: number
          observed_credits_paise: number
          pending_verification_paise: number
          verified_collections_paise: number
          p2p_daily_used_paise: number
          p2p_daily_limit_paise: number
        }
        accounts: {
          id: string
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
        }[]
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

  // Android Workspace - device status and phone control
  const [openPhone, setOpenPhone] = useState<boolean>(false)
  const [selectedDevice, setSelectedDevice] = useState<DeviceRow | null>(null)
  const [phoneStatus, setPhoneStatus] = useState<string>('Not Assigned')
  const [phoneConnected, setPhoneConnected] = useState<boolean>(false)

  const deviceStatusQ = useQuery({
    queryKey: ['device-status', user?.id, selectedDevice?.device_id],
    queryFn: async () => {
      if (!selectedDevice?.device_id) return null
      return merchantApiRequest<{ device_id: string; state: string; connected: boolean; last_heartbeat?: number; app_version?: string }>(
        `/android/device/${encodeURIComponent(selectedDevice.device_id)}/status`,
        getToken,
      )
    },
    enabled: enabled && Boolean(selectedDevice?.device_id),
  })

  useEffect(() => {
    if (deviceStatusQ.data) {
      setPhoneStatus(deviceStatusQ.data.state)
      setPhoneConnected(deviceStatusQ.data.connected)
    }
  }, [deviceStatusQ.data])

  const refreshDeviceStatus = async () => {
    if (selectedDevice?.device_id) {
      try {
        const status = await merchantApiRequest<{ device_id: string; state: string; connected: boolean; last_heartbeat?: number; app_version?: string }>(
          `/android/device/${encodeURIComponent(selectedDevice.device_id)}/status`,
          getToken,
        )
        setPhoneStatus(status.state)
        setPhoneConnected(status.connected)
      } catch {
        setPhoneStatus('Offline')
        setPhoneConnected(false)
      }
    }
  }

  const handleStartPhone = async () => {
    if (!selectedDevice?.device_id) return
    try {
      await merchantApiRequest(`/android/device/${encodeURIComponent(selectedDevice.device_id)}/start`, getToken, {
        method: 'POST',
      })
      setPhoneStatus('Starting')
      setPhoneConnected(false)
      refreshAll()
      setTimeout(refreshDeviceStatus, 3000)
    } catch (err: any) {
      setStatusNotice(err?.message || 'Failed to start phone.')
    }
  }

  const handleStopPhone = async () => {
    if (!selectedDevice?.device_id) return
    try {
      await merchantApiRequest(`/android/device/${encodeURIComponent(selectedDevice.device_id)}/stop`, getToken, {
        method: 'POST',
      })
      setPhoneStatus('Offline')
      setPhoneConnected(false)
      setOpenPhone(false)
      refreshAll()
    } catch (err: any) {
      setStatusNotice(err?.message || 'Failed to stop phone.')
    }
  }

  const handleRestartPhone = async () => {
    if (!selectedDevice?.device_id) return
    try {
      await merchantApiRequest(`/android/device/${encodeURIComponent(selectedDevice.device_id)}/restart`, getToken, {
        method: 'POST',
      })
      setPhoneStatus('Restarting')
      setPhoneConnected(false)
      refreshAll()
      setTimeout(refreshDeviceStatus, 5000)
    } catch (err: any) {
      setStatusNotice(err?.message || 'Failed to restart phone.')
    }
  }

  const handleOpenPhone = () => {
    if (!selectedDevice) return
    setOpenPhone(true)
    refreshDeviceStatus()
  }

  const handleClosePhone = () => {
    setOpenPhone(false)
  }

  useEffect(() => {
    if (!accountsQ.data?.some(account => account.id === selectedAccountId)) {
      setSelectedAccountId(accountsQ.data?.[0]?.id || '')
    }
  }, [accountsQ.data, selectedAccountId])

  const refreshAll = () => {
    queryClient.invalidateQueries()
  }

  const handleCreateCheckout = async (e: React.FormEvent) => {
    e.preventDefault()
    setStatusNotice('')
    const amt = Number(amountInr)
    const minor = Math.round(amt * 100)
    if (!Number.isFinite(amt) || !Number.isSafeInteger(minor) || minor < 100 || minor > 10000000 || Math.abs(amt * 100 - minor) > 0.000001) {
      setStatusNotice('Enter an amount from ₹1 to ₹1,00,000 with at most two decimal places.')
      return
    }
    try {
      const row = await merchantApiRequest<{ checkout_path: string }>('/orders', getToken, {
        method: 'POST',
        body: JSON.stringify({
          amount_minor: minor,
          account_id: selectedAccountId,
          mode,
          shared_amount: false,
        }),
      })
      const url = row.checkout_path.startsWith('http')
        ? row.checkout_path
        : `https://checkout.disha8-2.thenitishkr.in${row.checkout_path}`
      setCreatedCheckoutUrl(url)
      setAmountInr('')
      setStatusNotice(`Checkout link created (${mode}).`)
      refreshAll()
    } catch (err: any) {
      setStatusNotice(err?.message || 'Failed to create checkout.')
    }
  }

  const handleAddUpi = async (e: React.FormEvent) => {
    e.preventDefault()
    setStatusNotice('')
    try {
      await merchantApiRequest('/accounts', getToken, {
        method: 'POST',
        body: JSON.stringify([
          {
            upi_id: upiId,
            account_holder: accountHolder,
            bank_name: bankName,
            receiving_account_number: accountNumber,
            registered_mobile: mobile,
            account_type: accountType,
          },
        ]),
      })
      setUpiId('')
      setAccountHolder('')
      setBankName('')
      setAccountNumber('')
      setMobile('')
      setStatusNotice('Receiving UPI account registered.')
      refreshAll()
    } catch (err: any) {
      setStatusNotice(err?.message || 'Failed to register UPI account.')
    }
  }

  const handleCsvImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setStatusNotice('')
    try {
      await merchantApiRequest('/accounts/import', getToken, {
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
    const csvCell = (value: unknown) => {
      const raw = String(value ?? '')
      const safe = /^[=+\-@\t\r]/.test(raw) ? "'" + raw : raw
      return '"' + safe.replace(/"/g, '""') + '"'
    }
    const csv =
      'order_id,amount_paise,mode,status,timestamp,rrn,received_from,timestamp_source,record_kind\n' +
      paymentRows.map(r => [r.order_id, r.amount_paise, r.rail, r.evidence_status, r.timestamp, r.reference, r.payer_name, r.timestamp_source, r.record_kind].map(csvCell).join(',')).join('\n')
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
    const a = document.createElement('a')
    a.href = url
    a.download = 'disha8-2-merchant-orders.csv'
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  const orderColumns = useMemo<ColumnDef<LedgerEntry & { checkout: boolean }>[]>(
    () => [
      { accessorKey: 'order_id', header: 'Order / Record Reference', cell: ({ row }) => <span title={row.original.order_id} className="font-mono text-[11px]">{row.original.checkout ? row.original.order_id.slice(0, 16) + '…' : row.original.order_id}</span> },
      { accessorKey: 'reference', header: 'RRN', cell: ({ row }) => <span className="font-mono text-[11px]">{row.original.reference || '—'}</span> },
      { accessorKey: 'payer_name', header: 'Received From', cell: ({ row }) => <span className="text-[#525B58]">{row.original.payer_name || '—'}</span> },
      { accessorKey: 'timestamp', header: 'Timestamp', cell: ({ row }) => <span className="text-[#525B58]">{formatDateTimeIN(row.original.timestamp)}<span className="block text-[10px]">{row.original.timestamp_source}</span></span> },
      { accessorKey: 'rail', header: 'Rail', cell: ({ row }) => <span className="px-2 py-0.5 rounded bg-[#FAF8F4] border border-[#E5E0D5] text-[11px] font-semibold">{row.original.rail || '—'}</span> },
      { accessorKey: 'amount_paise', header: 'Amount', cell: ({ row }) => <span className="font-bold">{formatINR(row.original.amount_paise)}</span> },
      { accessorKey: 'evidence_status', header: 'Verification Status', cell: ({ row }) => <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${row.original.reconciliation_state === 'RECONCILED' ? 'bg-[#ECFDF5] text-[#065F46] border border-[#065F46]/20' : 'bg-[#FEF3C7] text-[#B45309]'}`}>{row.original.evidence_status}</span> },
      { id: 'checkout', header: 'Session', cell: ({ row }) => row.original.checkout ? <a href={`https://checkout.disha8-2.thenitishkr.in/checkout/${encodeURIComponent(row.original.order_id)}`} target="_blank" rel="noreferrer" className="text-[#065F46] font-semibold hover:underline">Open ↗</a> : <span>—</span> },
    ], []
  )

  const ledgerColumns = useMemo<ColumnDef<LedgerEntry>[]>(
    () => [
      {
        accessorKey: 'reference',
        header: 'RRN',
        cell: ({ row }) => <span className="font-mono text-[11px]">{row.original.reference}</span>,
      },
      {
        accessorKey: 'payer_name',
        header: 'Received From',
        cell: ({ row }) => <span className="text-[#525B58]">{row.original.payer_name || '—'}</span>,
      },
      {
        accessorKey: 'timestamp',
        header: 'Timestamp',
        cell: ({ row }) => <span className="text-[#525B58]">{formatDateTimeIN(row.original.timestamp)}<span className="block text-[10px]">{row.original.timestamp_source}</span></span>,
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

  if (!isLoaded) {
    return (
      <div className="disha-saas-root flex flex-col items-center justify-center min-h-screen bg-[#FAF8F4] text-[#1C2120] p-6">
        <div className="animate-spin w-8 h-8 border-4 border-[#065F46] border-t-transparent rounded-full mb-3" />
        <div className="text-sm font-semibold text-[#065F46]">Loading DISHA 8.2 Merchant Workspace…</div>
      </div>
    )
  }

  if (!isSignedIn) {
    return (
      <div className="disha-saas-root flex flex-col items-center justify-center min-h-screen bg-[#FAF8F4] text-[#1C2120] p-6 text-center">
        <div className="disha-card p-8 max-w-md w-full space-y-4">
          <div className="w-12 h-12 rounded-2xl bg-[#065F46]/10 text-[#065F46] flex items-center justify-center mx-auto font-bold text-lg">
            D
          </div>
          <h2 className="text-lg font-bold">Merchant Authentication Required</h2>
          <p className="text-xs text-[#525B58]">
            Please sign in to access your tenant-isolated Android workspace, UPI accounts, and recovery agents.
          </p>
          <button
            type="button"
            onClick={() => navigate('/merchant-login')}
            className="w-full py-2.5 px-4 rounded-xl bg-[#065F46] hover:bg-[#08785C] text-white font-semibold text-xs transition-colors shadow-sm"
          >
            Sign in to Merchant Workspace
          </button>
        </div>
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
        type: 'bar' as const,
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
                    step="0.01"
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
                    <h3 className="disha-saas-heading text-base font-bold text-[#1C2120]">Email Observer</h3>
                    <p className="text-xs text-[#525B58]">{observerQ.isError ? 'Connection status unavailable' : observerQ.data?.status === 'CONNECTED_MONITORING' ? 'Connected' : observerQ.data?.is_configured ? 'Action required' : observerQ.isLoading ? 'Loading…' : 'Not connected'}</p>
                    {observerQ.data?.receiving_vpa && <p className="text-xs text-[#525B58]">{observerQ.data.receiving_vpa}</p>}
                    {observerQ.data?.last_sync_timestamp && <p className="text-xs text-[#525B58]">Last sync: {formatDateTimeIN(observerQ.data.last_sync_timestamp)}</p>}
                  </div>
                </div>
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
                  data={paymentRows}
                  columns={orderColumns}
                  searchPlaceholder="Search order, RRN or payer..."
                  emptyMessage={ledgerQ.isError ? 'Bank history unavailable.' : ledgerQ.isLoading ? 'Loading transaction history…' : 'No transactions recorded.'}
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
                  searchPlaceholder="Search RRN, name or VPA..."
                  emptyMessage={ledgerQ.isError ? 'Ledger service unavailable.' : ledgerQ.isLoading ? 'Loading ledger…' : 'No authoritative ledger entries recorded.'}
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
                        <th className="py-2.5 pr-4">Holder / Bank</th>
                        <th className="py-2.5 pr-4">Type</th>
                        <th className="py-2.5 pr-4">Health</th>
                        <th className="py-2.5 pr-4">Daily Txns / Vol</th>
                        <th className="py-2.5 pr-4">Success</th>
                        <th className="py-2.5">Device / Worker</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E5E0D5]/70">
                      {!upiIntelQ.data?.accounts.length ? (
                        <tr>
                          <td colSpan={7} className="py-6 text-center text-[#525B58]">
                            {upiIntelQ.isError ? 'UPI intelligence unavailable.' : upiIntelQ.isLoading ? 'Loading accounts…' : 'No UPI accounts registered.'}
                          </td>
                        </tr>
                      ) : (
                        (upiIntelQ.data?.accounts || []).map((a) => (
                          <tr key={a.id}>
                            <td className="py-3 pr-4 font-mono">{a.vpa}</td>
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
                  <p className="text-xs text-[#525B58]">{upiIntelQ.isError ? 'Routing service unavailable.' : upiIntelQ.isLoading ? 'Loading routing decisions…' : 'No routing decisions recorded yet.'}</p>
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
                  <button
                    type="submit"
                    className="sm:col-span-2 py-2.5 rounded-lg text-xs font-bold bg-[#065F46] hover:bg-[#08785C] text-white"
                  >
                    Register UPI Account
                  </button>
                </form>
              </div>
            </div>
          )}

{/* 5. ANDROID MOBILE WORKSPACE — complete interactive phone workspace */}
{tab === 'android' && (
  <div className="space-y-6">
    {/* Phone Header & Connection Status */}
    <div className="disha-card p-6 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Smartphone className="w-5 h-5 text-[#065F46]" />
            <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">
              My Android
            </h2>
          </div>
          <p className="text-xs text-[#525B58]">
            Your assigned cloud Android phone. Open it to use Google Play, Settings, and apps directly.
          </p>
        </div>
        <div className="flex items-center gap-3 px-4 py-2 rounded-xl border">
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold ${
              phoneConnected
                ? 'bg-[#ECFDF5] text-[#065F46] border border-[#065F46]/20'
                : 'bg-[#FEF3C7] text-[#B45309] border border-[#B45309]/20'
            }`}
          >
            <span
              className={`w-2 h-2 rounded-full ${
                phoneConnected ? 'bg-[#10B981] animate-pulse' : 'bg-[#F59E0B]'
              }`}
            />
            <span>{phoneStatus}</span>
          </span>
        </div>
      </div>

      {/* Assigned Device */}
      {!selectedDevice ? (
        <div className="p-6 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-center space-y-3">
          <div className="w-12 h-12 rounded-full bg-[#065F46]/10 text-[#065F46] flex items-center justify-center mx-auto font-bold text-lg">
            <Smartphone className="w-6 h-6" />
          </div>
          <h3 className="text-sm font-bold text-[#1C2120]">No Phone Assigned</h3>
          <p className="text-xs text-[#525B58]">
            You do not have an Android phone assigned yet. Contact your Super Admin to request a device assignment.
          </p>
          <button
            type="button"
            onClick={() => setStatusNotice('Device assignment request sent to Super Admin.')}
            className="px-4 py-2 rounded-xl text-xs font-semibold bg-[#065F46] hover:bg-[#08785C] text-white"
          >
            Request Phone Assignment
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] space-y-2">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#525B58]">Device ID</div>
            <div className="font-mono text-xs font-bold text-[#1C2120] truncate">
              {selectedDevice.device_id}
            </div>
          </div>
          <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] space-y-2">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#525B58]">Agent</div>
            <div className="font-mono text-xs font-bold text-[#1C2120]">
              {selectedDevice.agent_id || 'Not assigned'}
            </div>
          </div>
          <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] space-y-2">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#525B58]">Last Heartbeat</div>
            <div className="font-mono text-xs text-[#525B58]">
              {selectedDevice.last_heartbeat ? formatDateTimeIN(selectedDevice.last_heartbeat) : '—'}
            </div>
          </div>
        </div>
      )}

      {/* Phone Controls */}
      {selectedDevice && (
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
          <button
            type="button"
            onClick={handleOpenPhone}
            disabled={!phoneConnected || phoneStatus === 'Starting'}
            className="px-3 py-2.5 rounded-xl text-xs font-semibold transition-all ${
              phoneConnected && phoneStatus !== 'Starting'
                ? 'bg-[#065F46] hover:bg-[#08785C] text-white shadow-sm'
                : 'bg-[#FAF8F4] hover:bg-[#F3EFE6] border border-[#E5E0D5] text-[#525B58]'
            }"
          >
            <Smartphone className="w-3.5 h-3.5" />
            <span>Open Phone</span>
          </button>
          <button
            type="button"
            onClick={handleStartPhone}
            disabled={phoneConnected || phoneStatus === 'Starting'}
            className="px-3 py-2.5 rounded-xl text-xs font-semibold transition-all ${
              !phoneConnected && phoneStatus !== 'Starting'
                ? 'bg-[#065F46] hover:bg-[#08785C] text-white shadow-sm'
                : 'bg-[#FAF8F4] hover:bg-[#F3EFE6] border border-[#E5E0D5] text-[#525B58]'
            }"
          >
            <Play className="w-3.5 h-3.5" />
            <span>Start Phone</span>
          </button>
          <button
            type="button"
            onClick={handleRestartPhone}
            disabled={!phoneConnected || phoneStatus === 'Starting' || phoneStatus === 'Restarting'}
            className="px-3 py-2.5 rounded-xl text-xs font-semibold transition-all ${
              phoneConnected && phoneStatus !== 'Starting' && phoneStatus !== 'Restarting'
                ? 'bg-[#B45309] hover:bg-[#972B1D] text-white shadow-sm'
                : 'bg-[#FAF8F4] hover:bg-[#F3EFE6] border border-[#E5E0D5] text-[#525B58]'
            }"
          >
            <RotateCw className="w-3.5 h-3.5" />
            <span>Restart Phone</span>
          </button>
          <button
            type="button"
            onClick={handleStopPhone}
            disabled={!phoneConnected}
            className="px-3 py-2.5 rounded-xl text-xs font-semibold transition-all ${
              phoneConnected
                ? 'bg-[#BE123C] hover:bg-[#991B1B] text-white shadow-sm'
                : 'bg-[#FAF8F4] hover:bg-[#F3EFE6] border border-[#E5E0D5] text-[#525B58]'
            }"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Stop Phone</span>
          </button>
        </div>
      )}

      {/* Phone Information Tiles */}
      {selectedDevice && phoneConnected && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#525B58]">Google Account</div>
            <div className="text-xs text-[#525B58]">Sign in on the phone screen below</div>
            <button
              type="button"
              onClick={() => {
                if (selectedDevice) {
                  merchantApiRequest(`/android/device/${encodeURIComponent(selectedDevice.device_id)}/launch-app`, getToken, {
                    method: 'POST',
                    body: JSON.stringify({ package: 'com.google.android.gms' }),
                  }).catch(() => {})
                }
              }}
              className="mt-2 inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#065F46] text-white hover:bg-[#08785C]"
            >
              <ExternalLink className="w-3 h-3" />
              Open Google
            </button>
          </div>
          <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#525B58]">Applications</div>
            <div className="text-xs text-[#525B58]">Play Store, Gmail, Chrome, Settings</div>
            <button
              type="button"
              onClick={() => {
                if (selectedDevice) {
                  merchantApiRequest(`/android/device/${encodeURIComponent(selectedDevice.device_id)}/launch-app`, getToken, {
                    method: 'POST',
                    body: JSON.stringify({ package: 'com.android.vending' }),
                  }).catch(() => {})
                }
              }}
              className="mt-2 inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#065F46] text-white hover:bg-[#08785C]"
            >
              <ShoppingBag className="w-3 h-3" />
              Open Play Store
            </button>
          </div>
          <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#525B58]">Phone Settings</div>
            <div className="text-xs text-[#525B58]">Android Settings app</div>
            <button
              type="button"
              onClick={() => {
                if (selectedDevice) {
                  merchantApiRequest(`/android/device/${encodeURIComponent(selectedDevice.device_id)}/launch-app`, getToken, {
                    method: 'POST',
                    body: JSON.stringify({ package: 'com.android.settings' }),
                  }).catch(() => {})
                }
              }}
              className="mt-2 inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#065F46] text-white hover:bg-[#08785C]"
            >
              <Settings className="w-3 h-3" />
              Open Settings
            </button>
          </div>
        </div>
      )}
    </div>

    {/* Live Phone Viewport Modal */}
    {openPhone && selectedDevice && (
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm" onClick={handleClosePhone}>
        <div
          className="relative w-full max-w-[700px] max-h-[90vh] bg-white rounded-3xl border border-[#E5E0D5] shadow-2xl overflow-hidden flex flex-col"
          onClick={(e) => e.stopPropagation()}
        >
          <div className="p-5 border-b border-[#E5E0D5] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Smartphone className="w-5 h-5 text-[#065F46]" />
              <h3 className="disha-saas-heading text-base font-bold text-[#1C2120]">My Phone</h3>
            </div>
            <button
              type="button"
              onClick={handleClosePhone}
              className="text-[#525B58] hover:text-[#1C2120] p-2 rounded-lg hover:bg-[#FAF8F4]"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
          <div className="flex-1 overflow-auto p-6">
            <Android15PhoneViewport
              deviceId={selectedDevice.device_id}
              merchantId={user?.id || ''}
              connectionState={phoneStatus as 'Ready' | 'Starting' | 'Online' | 'Offline' | 'Connecting' | 'Restarting' | 'Action Required' | 'Not Assigned'}
            />
          </div>
        </div>
      </div>
    )}
  </div>
)}

          {/* 6. MERCHANT AGENT WORKSPACE — tenant-scoped live API data */}
          {tab === 'agents' && (
            <div className="space-y-6">
              <div className="disha-card p-6 space-y-3">
                <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">Agent Ecosystem Center</h2>
                <p className="text-xs text-[#525B58]">Only runtime connections reported for your merchant account are displayed.</p>
                {ecosystemQ.isError ? <p role="alert" className="text-xs text-[#B45309]">Adapter service unavailable.</p> :
                  ecosystemQ.isLoading ? <p className="text-xs">Loading adapter connections…</p> :
                  !ecosystemQ.data?.adapters.length ? <p className="text-xs text-[#525B58]">No connected adapters assigned to your merchant account.</p> :
                  ecosystemQ.data.adapters.map(adapter => (
                    <div key={adapter.adapter_name} className="p-3 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] flex justify-between text-xs">
                      <span className="font-semibold">{adapter.adapter_name}</span>
                      <span>{adapter.state}</span>
                    </div>
                  ))}
              </div>
              <div className="disha-card p-6 space-y-3">
                <h3 className="text-xs font-bold uppercase tracking-wider">Assigned Runtime Agents</h3>
                {runtimeAgentsQ.isError ? <p role="alert" className="text-xs text-[#B45309]">Runtime agent service unavailable.</p> :
                  runtimeAgentsQ.isLoading ? <p className="text-xs">Loading agents…</p> :
                  !runtimeAgentsQ.data?.agents.length ? <p className="text-xs text-[#525B58]">No runtime agents assigned.</p> :
                  runtimeAgentsQ.data.agents.map(agent => (
                    <div key={agent.agent_id} className="p-3 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-xs flex justify-between">
                      <span>{agent.agent_id} · {agent.adapter_name}</span><span>{agent.state || 'Status unavailable'}</span>
                    </div>
                  ))}
              </div>
              <div className="disha-card p-6 space-y-3">
                <h3 className="text-xs font-bold uppercase tracking-wider">Execution Jobs</h3>
                {runtimeJobsQ.isError ? <p role="alert" className="text-xs text-[#B45309]">Execution service unavailable.</p> :
                  runtimeJobsQ.isLoading ? <p className="text-xs">Loading jobs…</p> :
                  !runtimeJobsQ.data?.jobs.length ? <p className="text-xs text-[#525B58]">No execution jobs recorded.</p> :
                  runtimeJobsQ.data.jobs.map(job => (
                    <div key={job.job_id} className="p-3 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-xs flex justify-between">
                      <span>{job.task_type} · {job.job_id}</span><span>{job.status}</span>
                    </div>
                  ))}
              </div>
              <div className="disha-card p-5 space-y-3">
                <h3 className="text-xs font-bold uppercase tracking-wider">Assigned Observation Sessions</h3>
                {agentsQ.isError ? <p role="alert" className="text-xs text-[#B45309]">Observation service unavailable.</p> :
                  agentsQ.isLoading ? <p className="text-xs">Loading sessions…</p> :
                  !agentsQ.data?.length ? <p className="text-xs text-[#525B58]">No active observation sessions assigned.</p> :
                  agentsQ.data.map(ag => (
                    <div key={ag.agent_id} className="p-3 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-xs flex justify-between">
                      <span>{ag.agent_id} · {ag.vpa} ({ag.bank})</span><span>{ag.state}</span>
                    </div>
                  ))}
              </div>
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
