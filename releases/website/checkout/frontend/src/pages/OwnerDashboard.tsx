import React, { useState, useEffect, useMemo } from 'react'
import { useUser, useAuth, useClerk, UserButton } from '@clerk/react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { ColumnDef } from '@tanstack/react-table'
import {
  LayoutGrid,
  Users,
  Smartphone,
  Network,
  Workflow,
  Cloud,
  Landmark,
  Code2,
  ShieldAlert,
  RefreshCw,
  LogOut,
  Menu,
  X,
  ExternalLink,
  PlusCircle,
  Mail,
  ShieldCheck,
  CheckCircle2,
  RotateCw,
  Activity,
  Sparkles,
  Terminal,
  Receipt,
  ScrollText,
  Search,
  AlertCircle,
  Play,
} from 'lucide-react'

import { apiRequest } from '../lib/api'
import { formatINR, formatDateTimeIN, maskEmail } from '../lib/format'
import { DataTable } from '../components/saas/DataTable'
import { OperationsTopology, OperationsInventory } from '../components/saas/OperationsTopology'
import { ApiActivityScene, type ApiActivitySnapshot } from '../components/saas/ApiActivityScene'
import { DaaceHistory, type DaaceHistoryData } from '../components/saas/DaaceHistory'
import { Android15PhoneViewport } from '../components/saas/Android15PhoneViewport'

type AdminTab =
  | 'executive'
  | 'merchants'
  | 'fleet'
  | 'agents'
  | 'email'
  | 'n8n'
  | 'aws'
  | 'finance'
  | 'api'
  | 'security'
  | 'transactions'
  | 'daace'
  | 'audit'

interface FleetDevice {
  device_id: string
  merchant_id: string
  merchant_name?: string | null
  merchant_email?: string | null
  agent_id?: string | null
  device_type: string
  status: string
  last_heartbeat: number
  worker_count: number
  upi_registered: boolean
}

interface ApiEndpointRow {
  path: string
  methods: string[]
  name: string
  category?: string
  avg_latency_ms?: number
}

interface AwsInventory {
  status: 'QUERIED' | 'PARTIAL' | 'UNAVAILABLE'
  resources?: Record<string, any>[]
  errors?: Record<string, string>
  last_updated?: number
}

function awsMoney(amount?: number, currency?: string) {
  return typeof amount === 'number' && currency && /^[A-Z]{3}$/.test(currency)
    ? new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(amount)
    : 'Unavailable'
}

export const OwnerDashboard: React.FC = () => {
  const { isLoaded, isSignedIn, user } = useUser()
  const { getToken } = useAuth()
  const { signOut } = useClerk()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const isAuthorized = isLoaded && isSignedIn

  const [tab, setTab] = useState<AdminTab>(() => window.location.pathname.endsWith('/owner-dashboard/daace') ? 'daace' : 'executive')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [notice, setNotice] = useState('')

  // Onboarding form
  const [newMerchantName, setNewMerchantName] = useState('')
  const [selectedMerchant, setSelectedMerchant] = useState('')
  const [merchantAction, setMerchantAction] = useState<string | null>(null)
  const [provMerchantId, setProvMerchantId] = useState('')
  const [provDeviceId, setProvDeviceId] = useState('')
  const [provEmail, setProvEmail] = useState('')
  const [provBiz, setProvBiz] = useState('')

  useEffect(() => {
    if (isLoaded && !isSignedIn) {
      navigate('/superadmin-login', { replace: true })
    }
  }, [isLoaded, isSignedIn, navigate])

  const overviewQ = useQuery({
    queryKey: ['sa-overview'],
    queryFn: () => apiRequest<Record<string, any>>('/superadmin/overview', getToken),
    enabled: isAuthorized,
  })

  const merchantsQ = useQuery({
    queryKey: ['sa-merchants'],
    queryFn: () => apiRequest<{ id: string; name: string }[]>('/owner/merchants', getToken),
    enabled: isAuthorized,
  })

  const fleetQ = useQuery({
    queryKey: ['sa-fleet'],
    queryFn: () => apiRequest<{ total_devices: number; fleet: FleetDevice[] }>('/super-admin/device-fleet', getToken),
    enabled: isAuthorized,
  })

  const n8nQ = useQuery({
    queryKey: ['sa-n8n'],
    queryFn: () =>
      apiRequest<{
        available: boolean
        reason?: string
        workflows: any[]
        studio_url?: string
        total_active?: number
        executions_today?: number
        success_rate?: string
        mode?: string
      }>('/superadmin/n8n/workflows', getToken),
    enabled: isAuthorized,
  })

  const callbackQ = useQuery({
    queryKey: ['sa-external-callback'],
    queryFn: () => apiRequest<{ external_callback_status: 'NOT_REQUIRED' | 'CONFIGURATION_REQUIRED' | 'CONFIGURED'; first_party_callback_status?: 'CONFIGURATION_REQUIRED' | 'CONFIGURED' }>('/owner/dashboard/integrations', getToken),
    enabled: isAuthorized && tab === 'n8n',
  })

  const awsResourcesQ = useQuery({
    queryKey: ['sa-aws-resources'],
    queryFn: () => apiRequest<AwsInventory>('/superadmin/aws/inventory', getToken),
    enabled: isAuthorized,
  })

  const awsBillingQ = useQuery({
    queryKey: ['sa-aws-billing'],
    queryFn: () => apiRequest<Record<string, any>>('/superadmin/aws/billing', getToken),
    enabled: isAuthorized,
  })

  const awsCreditsQ = useQuery({
    queryKey: ['sa-aws-credits'],
    queryFn: () => apiRequest<Record<string, any>>('/superadmin/aws/credits', getToken),
    enabled: isAuthorized,
  })

  const apiTelemetryQ = useQuery({
    queryKey: ['sa-api-telemetry'],
    queryFn: () =>
      apiRequest<{ service: string; endpoint_count: number; endpoints: ApiEndpointRow[]; category_counts: Record<string,number>; activity?: ApiActivitySnapshot|null }>(
        '/superadmin/api-telemetry',
        getToken
      ),
    enabled: isAuthorized,
    refetchInterval: tab === 'api' ? 2000 : false,
  })

  const securityQ = useQuery({
    queryKey: ['sa-security'],
    queryFn: () => apiRequest<any[]>('/superadmin/security', getToken),
    enabled: isAuthorized,
  })

  const daaceQ = useQuery({
    queryKey: ['sa-daace-operations'],
    queryFn: () => apiRequest<DaaceHistoryData>('/owner/dashboard/daace', getToken),
    enabled: isAuthorized && tab === 'daace',
    refetchInterval: 10000,
    retry: false,
  })

  const transactionHistoryQ = useQuery({
    queryKey: ['sa-transaction-history'],
    queryFn: () => apiRequest<{rows: {id:string; merchant:string; amount_minor:number; status:string; created:number}[]}>('/owner/dashboard/transactions', getToken),
    enabled: isAuthorized && tab === 'transactions',
  })
  const auditHistoryQ = useQuery({
    queryKey: ['sa-audit-history'],
    queryFn: () => apiRequest<{rows: {id:number; event:string; created:number}[]}>('/owner/dashboard/audit', getToken),
    enabled: isAuthorized && tab === 'audit',
  })
  const ledgerQ = useQuery({
    queryKey: ['sa-ledger'],
    queryFn: () => apiRequest<{ rows: any[] }>('/owner/dashboard/ledger', getToken),
    enabled: isAuthorized,
  })

  const saUpiIntelQ = useQuery({
    queryKey: ['sa-upi-intel'],
    queryFn: () =>
      apiRequest<{
        summary: {
          attempted_volume_paise: number
          observed_credits_paise: number
          pending_verification_paise: number
          verified_collections_paise: number
        }
        accounts: any[]
        rotation_log: any[]
      }>('/superadmin/upi-intelligence', getToken),
    enabled: isAuthorized,
  })

  const adapterInventoryQ = useQuery({
    queryKey: ['sa-dacp-adapters'],
    queryFn: () => apiRequest<{adapters: {adapter_name: string; state: string; configured?:boolean; last_checked?:number|null}[]}>('/dacp/adapters', getToken),
    enabled: isAuthorized && tab === 'agents',
    refetchInterval: 15000,
  })
  const agentInventoryQ = useQuery({
    queryKey: ['sa-dacp-agents'],
    queryFn: () => apiRequest<{agents: {agent_id: string; adapter_name: string; state?: string}[]}>('/dacp/agents', getToken),
    enabled: isAuthorized && tab === 'agents',
  })
  const agentJobsQ = useQuery({
    queryKey: ['sa-dacp-jobs'],
    queryFn: () => apiRequest<{jobs: {job_id: string; task_type: string; status: string}[]}>('/dacp/execution/jobs', getToken),
    enabled: isAuthorized && tab === 'agents',
  })

  const emailObserverQ = useQuery({
    queryKey: ['sa-email-observer'],
    queryFn: () => apiRequest<any>('/superadmin/email-observer/status', getToken),
    enabled: isAuthorized,
    refetchInterval: 5000,
  })

  const [pollingMail, setPollingMail] = useState(false)
  const [pollNotice, setPollNotice] = useState<string | null>(null)

  // Interactive Email Observer Configuration State
  const [showEmailModal, setShowEmailModal] = useState(false)
  const [emailInput, setEmailInput] = useState('')
  const [appPasswordInput, setAppPasswordInput] = useState('')
  const [receivingVpaInput, setReceivingVpaInput] = useState('')
  const [bankSenderInput, setBankSenderInput] = useState('')
  const [imapHostInput, setImapHostInput] = useState('imap.gmail.com')
  const [imapPortInput, setImapPortInput] = useState('993')
  const [isSavingEmail, setIsSavingEmail] = useState(false)
  const [emailSaveError, setEmailSaveError] = useState('')
  const [emailSaveSuccess, setEmailSaveSuccess] = useState('')

  const handleSaveEmail = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsSavingEmail(true)
    setEmailSaveError('')
    setEmailSaveSuccess('')
    try {
      await apiRequest('/superadmin/email-observer/configure', getToken, {
        method: 'POST',
        body: JSON.stringify({
          email: emailInput,
          app_password: appPasswordInput,
          receiving_vpa: receivingVpaInput,
          bank_sender: bankSenderInput,
          host: imapHostInput,
          port: parseInt(imapPortInput, 10),
        }),
      })
      setEmailSaveSuccess('Email connected successfully.')
      queryClient.invalidateQueries({ queryKey: ['sa-email-observer'] })
      setTimeout(() => {
        setShowEmailModal(false)
        setEmailSaveSuccess('')
        setAppPasswordInput('')
      }, 2000)
    } catch (err: any) {
      setEmailSaveError(err?.message || 'Connection failed. Please verify your email and 16-character Google App Password.')
    } finally {
      setIsSavingEmail(false)
    }
  }

  const handlePollMail = async () => {
    setPollingMail(true)
    try {
      const res = await apiRequest<any>('/superadmin/email-observer/poll', getToken, { method: 'POST' })
      const scan = res.scan
      const details = Object.entries(scan?.counts || {}).map(([reason, count]) => `${reason.replace(/_/g, ' ')}: ${count}`).join('; ')
      setPollNotice(scan?.status === 'POLL_BUSY'
        ? 'Observer is already scanning. Poll again when it finishes.'
        : `Mailbox scan: ${scan?.status || 'status unavailable'}. New credit observations: ${res.new_observations_found ?? 0}. ${details || 'No scan details available.'}`)
      queryClient.invalidateQueries({ queryKey: ['sa-email-observer'] })
      setTimeout(() => setPollNotice(null), 7000)
    } catch {
      setPollNotice('Failed to poll mailbox.')
    } finally {
      setPollingMail(false)
    }
  }

  const refreshAll = () => queryClient.invalidateQueries()

  const handleCreateMerchant = async () => {
    if (merchantAction || newMerchantName.trim().length < 3) return
    setMerchantAction('create')
    setNotice('')
    try {
      const created = await apiRequest<{ id: string }>('/owner/merchants', getToken, {
        method: 'POST',
        body: JSON.stringify({ name: newMerchantName.trim() }),
      })
      setNewMerchantName('')
      setSelectedMerchant(created.id)
      setNotice('Merchant tenant onboarded.')
      refreshAll()
    } catch (err: any) {
      setNotice(err?.message || 'Unable to create merchant.')
    } finally {
      setMerchantAction(null)
    }
  }

  const handleLinkMerchantLogin = async (merchant: { id: string; name: string }) => {
    if (merchantAction) return
    setMerchantAction(merchant.id)
    setNotice('')
    try {
      await apiRequest(`/owner/merchants/${merchant.id}/clerk-login`, getToken, { method: 'PUT' })
      await refreshAll()
      setNotice(`Your Merchant Portal login is linked to ${merchant.name}.`)
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Unable to link the Merchant Portal login.')
    } finally {
      setMerchantAction(null)
    }
  }

  const handleMerchantSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (selectedMerchant === 'new') {
      await handleCreateMerchant()
    } else {
      const merchant = merchantsQ.data?.find(({ id }) => id === selectedMerchant)
      if (merchant) await handleLinkMerchantLogin(merchant)
    }
  }

  const handleTriggerWorkflow = async (workflowId: string) => {
    try {
      const res = await apiRequest<{ ok: boolean; status: string; latency_ms?: number }>(
        `/superadmin/n8n/trigger/${workflowId}`,
        getToken,
        { method: 'POST' }
      )
      setNotice(res.ok ? `Workflow request accepted: ${res.status}` : `Workflow request failed: ${res.status}`)
      queryClient.invalidateQueries({ queryKey: ['sa-n8n'] })
    } catch (err: any) {
      setNotice(`Trigger failed: ${err.message || 'Workflow offline'}`)
    }
  }

  const handleProvisionDevice = async (e: React.FormEvent) => {
    e.preventDefault()
    setNotice('')
    try {
      const res = await apiRequest<{ device_id: string; worker_count: number }>(
        '/super-admin/provision-device',
        getToken,
        {
          method: 'POST',
          body: JSON.stringify({
            merchant_id: provMerchantId,
            device_id: provDeviceId,
            email: provEmail,
            business_name: provBiz,
          }),
        }
      )
      setNotice(`Provisioned ${res.device_id} with ${res.worker_count} workers.`)
      setProvDeviceId('')
      setProvEmail('')
      setProvBiz('')
      refreshAll()
    } catch (err: any) {
      setNotice(err?.message || 'Device provisioning failed.')
    }
  }

  const fleetColumns = useMemo<ColumnDef<FleetDevice>[]>(
    () => [
      { accessorKey: 'device_id', header: 'Device ID', cell: ({ row }) => <span className="font-mono text-[11px]">{row.original.device_id}</span> },
      { accessorKey: 'merchant_name', header: 'Merchant', cell: ({ row }) => row.original.merchant_name || row.original.merchant_id },
      { accessorKey: 'merchant_email', header: 'Owner (Masked)', cell: ({ row }) => maskEmail(row.original.merchant_email) },
      {
        accessorKey: 'device_type',
        header: 'Kind',
        cell: ({ row }) => row.original.device_type,
      },
      { accessorKey: 'worker_count', header: 'Workers' },
      {
        accessorKey: 'status',
        header: 'State',
        cell: ({ row }) => (
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
              row.original.status === 'ONLINE' ? 'bg-[#ECFDF5] text-[#065F46]' : 'bg-[#FEF3C7] text-[#B45309]'
            }`}
          >
            {row.original.status}
          </span>
        ),
      },
      { accessorKey: 'last_heartbeat', header: 'Last Heartbeat', cell: ({ row }) => formatDateTimeIN(row.original.last_heartbeat) },
    ],
    []
  )

  const apiColumns = useMemo<ColumnDef<ApiEndpointRow>[]>(
    () => [
      {
        accessorKey: 'category',
        header: 'Subsystem / Module',
        cell: ({ row }) => (
          <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-[#FAF8F4] border border-[#E5E0D5] text-[#1C2120]">
            {row.original.category || 'General'}
          </span>
        ),
      },
      {
        accessorKey: 'methods',
        header: 'Methods',
        cell: ({ row }) => (
          <div className="flex gap-1 flex-wrap">
            {row.original.methods.map((m) => (
              <span
                key={m}
                className={`px-1.5 py-0.5 rounded font-mono text-[9px] font-bold ${
                  m === 'GET'
                    ? 'bg-blue-50 text-blue-700 border border-blue-200'
                    : m === 'POST'
                    ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                    : m === 'DELETE'
                    ? 'bg-rose-50 text-rose-700 border border-rose-200'
                    : 'bg-amber-50 text-amber-700 border border-amber-200'
                }`}
              >
                {m}
              </span>
            ))}
          </div>
        ),
      },
      {
        accessorKey: 'path',
        header: 'Endpoint Path',
        cell: ({ row }) => <span className="font-mono text-[11px] font-medium text-[#1C2120]">{row.original.path}</span>,
      },
      {
        accessorKey: 'avg_latency_ms',
        header: 'Avg P99 Latency',
        cell: ({ row }) => (
          <span className="disha-tabular text-[11px] font-semibold text-[#065F46]">
            {row.original.avg_latency_ms ? `${row.original.avg_latency_ms}ms` : '<15ms'}
          </span>
        ),
      },
      {
        accessorKey: 'name',
        header: 'Handler Function',
        cell: ({ row }) => (
          <span className="font-mono text-[10px] text-[#525B58]">{row.original.name}</span>
        ),
      },
    ],
    []
  )

  if (!isLoaded) {
    return (
      <div className="disha-saas-root flex flex-col items-center justify-center min-h-screen bg-[#FAF8F4] text-[#1C2120] p-6">
        <div className="animate-spin w-8 h-8 border-4 border-[#065F46] border-t-transparent rounded-full mb-3" />
        <div className="text-sm font-semibold text-[#065F46]">Loading DISHA 8.2 Super Admin Intelligence Center.</div>
      </div>
    )
  }

  if (!isAuthorized) {
    return (
      <div className="disha-saas-root flex flex-col items-center justify-center min-h-screen bg-[#FAF8F4] text-[#1C2120] p-6 text-center">
        <div className="disha-card p-8 max-w-md w-full space-y-4">
          <div className="w-12 h-12 rounded-2xl bg-[#065F46]/10 text-[#065F46] flex items-center justify-center mx-auto font-bold text-lg">
            D
          </div>
          <h2 className="text-lg font-bold">Super Admin Authentication Required</h2>
          <p className="text-xs text-[#525B58]">
            Restricted to platform owners and executive administrators.
          </p>
          <button
            type="button"
            onClick={() => navigate('/superadmin-login')}
            className="w-full py-2.5 px-4 rounded-xl bg-[#065F46] hover:bg-[#08785C] text-white font-semibold text-xs transition-colors shadow-sm"
          >
            Sign in to Super Admin Center
          </button>
        </div>
      </div>
    )
  }

  const navItems: { id: AdminTab; label: string; icon: React.ReactNode }[] = [
    { id: 'executive', label: 'Overview', icon: <LayoutGrid className="w-4 h-4" /> },
    { id: 'merchants', label: 'Merchant Admin', icon: <Users className="w-4 h-4" /> },
    { id: 'fleet', label: 'Android Phones', icon: <Smartphone className="w-4 h-4" /> },
    { id: 'agents', label: 'Agents', icon: <Network className="w-4 h-4" /> },
    { id: 'email', label: 'Email Observer', icon: <Mail className="w-4 h-4" /> },
    { id: 'n8n', label: 'n8n Orchestration', icon: <Workflow className="w-4 h-4" /> },
    { id: 'aws', label: 'Cloud Resources', icon: <Cloud className="w-4 h-4" /> },
    { id: 'finance', label: 'Payments', icon: <Landmark className="w-4 h-4" /> },
    { id: 'api', label: 'Service Status', icon: <Code2 className="w-4 h-4" /> },
    { id: 'security', label: 'Security', icon: <ShieldAlert className="w-4 h-4" /> },
    { id: 'daace', label: 'DAACE Operations', icon: <Activity className="w-4 h-4" /> },
    { id: 'transactions', label: 'Transactions', icon: <Receipt className="w-4 h-4" /> },
    { id: 'audit', label: 'Activity Log', icon: <ScrollText className="w-4 h-4" /> },
  ]

  const adminEmail =
    user?.primaryEmailAddress?.emailAddress ||
    'Signed-in user'

  return (
    <div className="disha-saas-root flex">
      {sidebarOpen && (
        <div className="fixed inset-0 bg-black/25 z-30 lg:hidden" onClick={() => setSidebarOpen(false)} />
      )}

      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-[264px] bg-white border-r border-[#E5E0D5] flex flex-col justify-between transition-transform duration-200 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        <div className="overflow-y-auto">
          <div className="p-5 border-b border-[#E5E0D5] flex items-center justify-between">
            <a href="/" className="block">
              <div className="disha-saas-heading text-lg font-extrabold text-[#1C2120]">DISHA 8.2</div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#065F46]">
                Super Admin Intelligence
              </div>
            </a>
            <button type="button" onClick={() => setSidebarOpen(false)} className="lg:hidden text-[#525B58]">
              <X className="w-5 h-5" />
            </button>
          </div>

          <div className="p-4">
            <div className="p-3 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
              <div className="text-xs font-bold text-[#1C2120]">Platform Owner</div>
              <div className="text-[11px] text-[#525B58] truncate">{adminEmail}</div>
            </div>
          </div>

          <nav className="px-3 pb-4 space-y-1">
            {navItems.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setTab(item.id)
                  if (item.id === 'daace') navigate('/owner-dashboard/daace', { replace: true })
                  else if (tab === 'daace') navigate('/owner-dashboard', { replace: true })
                  setSidebarOpen(false)
                }}
                className={`w-full flex items-center gap-3 px-3.5 py-2 rounded-xl text-xs font-semibold transition-all ${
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

        <div className="p-4 border-t border-[#E5E0D5] space-y-1.5 shrink-0">
          <a
            href="/merchant-portal"
            className="w-full flex items-center justify-between px-3 py-2 rounded-lg text-xs text-[#525B58] hover:text-[#1C2120] hover:bg-[#FAF8F4]"
          >
            <span>Merchant Workspace</span>
            <ExternalLink className="w-3.5 h-3.5" />
          </a>
          <button
            type="button"
            onClick={async () => {
              if (isSignedIn) await signOut({ redirectUrl: '/superadmin-login' })
              else navigate('/superadmin-login', { replace: true })
            }}
            className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-[#BE123C] hover:bg-[#FFE4E6]/60"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Sign Out</span>
          </button>
        </div>
      </aside>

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
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#FAF8F4] hover:bg-[#F3EFE6] border border-[#E5E0D5]"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Refresh</span>
            </button>
            {isSignedIn && <UserButton />}
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-8 max-w-6xl w-full mx-auto space-y-6">
          {notice && (
            <div className="p-3.5 rounded-xl bg-[#ECFDF5] border border-[#065F46]/25 text-xs font-medium text-[#065F46]">
              {notice}
            </div>
          )}

          {/* 1. EXECUTIVE INTELLIGENCE */}
          {tab === 'executive' && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="disha-card-champagne p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">Total Merchants</div>
                  <div className="disha-tabular text-2xl font-extrabold mt-2 text-[#1C2120]">
                    {merchantsQ.isLoading ? 'Loading.' : (merchantsQ.data?.length ?? 'Unavailable')}
                  </div>
                  <div className="text-[10px] text-[#065F46] mt-1 font-semibold">Registered tenant inventory</div>
                </div>
                <div className="disha-card p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">Verified Volume</div>
                  <div className="disha-tabular text-2xl font-extrabold text-[#065F46] mt-2">
                    {overviewQ.isLoading
                      ? 'Loading.'
                      : (typeof overviewQ.data?.verified_volume_paise === 'number' ? formatINR(overviewQ.data.verified_volume_paise) : 'Unavailable')}
                  </div>
                  <div className="text-[10px] text-[#525B58] mt-1">Recorded verified volume</div>
                </div>
                <div className="disha-card p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">Android Phones</div>
                  <div className="disha-tabular text-2xl font-extrabold text-[#1C2120] mt-2 flex items-center gap-2">
                    <span>{fleetQ.data?.total_devices ?? 'Unavailable'} Enrolled</span>
                    <span className="w-2.5 h-2.5 rounded-full bg-[#10B981] animate-pulse" />
                  </div>
                  <div className="text-[10px] text-[#065F46] mt-1 font-semibold">Registered devices</div>
                </div>
                <div className="disha-card p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">n8n Orchestration</div>
                  <div className="text-xl font-bold mt-2 text-[#1C2120] flex items-center gap-1.5">
                    <Workflow className="w-4 h-4 text-[#065F46]" />
                    <span>{n8nQ.data?.available ? `${n8nQ.data.workflows.length} Workflows` : 'Unavailable'}</span>
                  </div>
                  <div className="text-[10px] text-[#065F46] mt-1 font-semibold">Workflow inventory</div>
                </div>
              </div>

              {/* Service Graph Topology (Replaces 3D Mesh Overlaps) */}
              <OperationsTopology onSelect={id => setTab(id as AdminTab)} nodes={[
                {id:'daace',label:'DAACE',status:'Open recorded lifecycle',tone:'unknown'},
                {id:'n8n',label:'n8n',status:n8nQ.data?.available ? n8nQ.data.workflows.length+' workflows reported' : 'Inventory unavailable',tone:n8nQ.data?.available?'recorded':'attention'},
                {id:'api',label:'API',status:apiTelemetryQ.data?apiTelemetryQ.data.endpoint_count+' registered routes':'Inventory unavailable',tone:apiTelemetryQ.data?'recorded':'unknown'},
                {id:'aws',label:'AWS',status:awsResourcesQ.data?.status === 'QUERIED'?(awsResourcesQ.data?.resources?.length ?? 0)+' resources reported':'Inventory unavailable',tone:awsResourcesQ.data?.status === 'QUERIED'?'recorded':'unknown'},
                {id:'agents',label:'Agents',status:'Open runtime registry',tone:'unknown'},
                {id:'security',label:'Security',status:'Open audit records',tone:'unknown'},
              ]}/>
            </div>
          )}

          {/* 2. MERCHANT ADMIN */}
          {tab === 'merchants' && (
            <div className="disha-card max-w-xl space-y-4 p-5 sm:p-6">
              <h2 className="disha-saas-heading text-base font-bold">Merchant setup</h2>
              <form onSubmit={handleMerchantSubmit} className="space-y-4">
                <div>
                  <label htmlFor="merchant-selection" className="block text-sm font-medium text-[#1C2120]">Merchant</label>
                  <select id="merchant-selection" required value={selectedMerchant}
                    disabled={merchantAction !== null || !merchantsQ.isSuccess}
                    onChange={(event) => setSelectedMerchant(event.target.value)}
                    className="mt-1.5 w-full rounded-lg border border-[#E5E0D5] bg-[#FAF8F4] px-3.5 py-2 text-sm">
                    <option value="" disabled>{merchantsQ.isLoading ? 'Loading merchants.' : 'Select a merchant'}</option>
                    {merchantsQ.data?.map(({ id, name }) => <option key={id} value={id}>{name} ({id.slice(0, 8)})</option>)}
                    <option value="new">Create a new merchant</option>
                  </select>
                  {merchantsQ.isError && <p role="alert" className="mt-2 text-sm text-[#BE123C]">{merchantsQ.error.message}</p>}
                </div>
                {selectedMerchant === 'new' && (
                  <div>
                    <label htmlFor="merchant-business-name" className="block text-sm font-medium text-[#1C2120]">Business legal name</label>
                    <input id="merchant-business-name" required minLength={3} maxLength={150}
                      value={newMerchantName} onChange={(e) => setNewMerchantName(e.target.value)}
                      className="mt-1.5 w-full rounded-lg border border-[#E5E0D5] bg-[#FAF8F4] px-3.5 py-2 text-sm" />
                  </div>
                )}
                <button type="submit" disabled={!selectedMerchant || merchantAction !== null || !merchantsQ.isSuccess}
                  className="rounded-lg bg-[#065F46] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
                  {merchantAction ? 'Saving.' : selectedMerchant === 'new' ? 'Create merchant' : 'Link my Clerk login'}
                </button>
              </form>
            </div>
          )}

          {/* 3. ANDROID FLEET & OBSERVATION COMMAND */}
          {tab === 'fleet' && (
            <div className="space-y-6">
              {/* Top Banner */}
              <div className="disha-card p-6 border-l-4 border-l-[#065F46] bg-gradient-to-r from-[#FAF8F4] via-white to-[#F5F1EA]">
                <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <span className="disha-badge border-[#065F46]/20 bg-[#065F46]/10 text-[#065F46] font-semibold text-xs">
                        <Smartphone className="w-3.5 h-3.5 inline mr-1" />
                        Phone & Payment Monitoring
                      </span>
                      <span className="text-xs text-[#525B58]"></span>
                    </div>
                    <h2 className="disha-saas-heading text-xl font-bold text-[#1C2120]">
                      Android Phones & Payment Monitoring
                    </h2>
                    <p className="text-xs text-[#525B58] mt-1 max-w-3xl leading-relaxed">
                      Manage your phones and review incoming bank payments.
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setEmailInput(emailObserverQ.data?.config?.authorized_email || ''); setReceivingVpaInput(emailObserverQ.data?.config?.receiving_vpa || ''); setBankSenderInput(emailObserverQ.data?.config?.bank_sender || '')
                        setShowEmailModal(true)
                      }}
                      className="px-4 py-2.5 rounded-xl bg-white hover:bg-[#FAF8F4] text-[#1C2120] border border-[#E5E0D5] text-xs font-bold transition-all shadow-xs flex items-center gap-2"
                    >
                      <Mail className="w-3.5 h-3.5 text-[#065F46]" />
                      Connect Email
                    </button>
                    <button
                      type="button"
                      disabled={pollingMail}
                      onClick={handlePollMail}
                      className="px-4 py-2.5 rounded-xl bg-[#065F46] hover:bg-[#047857] text-white text-xs font-bold transition-all shadow-sm flex items-center gap-2"
                    >
                      <RotateCw className={`w-3.5 h-3.5 ${pollingMail ? 'animate-spin' : ''}`} />
                      {pollingMail ? 'Checking payments…' : 'Check for Payments'}
                    </button>
                  </div>
                </div>

                {pollNotice && (
                  <div className="mt-4 p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 flex items-center gap-2 animate-in fade-in">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                    <span>{pollNotice}</span>
                  </div>
                )}

                {/* Interactive Mailbox Authorization Modal */}
                {showEmailModal && (
                  <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm animate-in fade-in">
                    <div className="relative w-full max-w-lg bg-white rounded-3xl border border-[#E5E0D5] p-6 shadow-2xl space-y-5">
                      <div className="flex items-center justify-between pb-3 border-b border-[#E5E0D5]">
                        <div className="flex items-center gap-2">
                          <div className="w-8 h-8 rounded-xl bg-[#ECFDF5] text-[#065F46] flex items-center justify-center font-bold">
                            <Mail className="w-4 h-4" />
                          </div>
                          <div>
                            <h3 className="font-bold text-[#1C2120] text-sm">Connect Payment Email</h3>
                            <p className="text-[11px] text-[#525B58]">Connect the email address that receives your bank alerts.</p>
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => setShowEmailModal(false)}
                          className="text-[#525B58] hover:text-[#1C2120] p-1.5 rounded-lg hover:bg-[#FAF8F4]"
                        >
                          <X className="w-4 h-4" />
                        </button>
                      </div>

                      <form onSubmit={handleSaveEmail} className="space-y-4">
                        <div className="space-y-1">
                          <label className="text-xs font-bold text-[#1C2120]">Email Address</label>
                          <input
                            type="email"
                            required
                            value={emailInput}
                            onChange={(e) => setEmailInput(e.target.value)}
                            placeholder="e.g. nitish@thenitishkr.in"
                            className="w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-xs font-mono focus:outline-hidden focus:border-[#065F46]"
                          />
                        </div>

                        <div className="space-y-1">
                          <div className="flex justify-between items-center">
                            <label className="text-xs font-bold text-[#1C2120]">Google app password</label>
                            
                          </div>
                          <input
                            type="password"
                            required
                            value={appPasswordInput}
                            onChange={(e) => setAppPasswordInput(e.target.value)}
                            placeholder="xxxx xxxx xxxx xxxx"
                            className="w-full px-3.5 py-2.5 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-xs font-mono tracking-widest focus:outline-hidden focus:border-[#065F46]"
                          />
                          <p className="text-[10px] text-[#525B58]">
                            Generate via Google Account &gt; Security &gt; 2-Step Verification &gt; App Passwords. Never enter your master Google password.
                          </p>
                        </div>

                        <div className="space-y-2">
                          <label className="text-xs font-bold">Registered receiving UPI ID</label>
                          <input required value={receivingVpaInput} onChange={e=>setReceivingVpaInput(e.target.value)} className="w-full px-3 py-2 border rounded-xl" placeholder="UPI ID" />
                          <label className="text-xs font-bold">Bank alert email address</label>
                          <input required type="email" value={bankSenderInput} onChange={e=>setBankSenderInput(e.target.value)} className="w-full px-3 py-2 border rounded-xl" placeholder="Actual bank sender" />
                        </div>
                        <details className="text-xs text-[#525B58]"><summary className="cursor-pointer">Advanced email settings</summary>
                        <div className="grid grid-cols-2 gap-3">
                          <div className="space-y-1">
                            <label className="text-xs font-bold text-[#1C2120]">IMAP Host</label>
                            <input
                              type="text"
                              required
                              value={imapHostInput}
                              onChange={(e) => setImapHostInput(e.target.value)}
                              className="w-full px-3.5 py-2 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-xs font-mono"
                            />
                          </div>
                          <div className="space-y-1">
                            <label className="text-xs font-bold text-[#1C2120]">Port (TLS)</label>
                            <input
                              type="number"
                              required
                              value={imapPortInput}
                              onChange={(e) => setImapPortInput(e.target.value)}
                              className="w-full px-3.5 py-2 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-xs font-mono"
                            />
                          </div>
                        </div>

                        </details>

                        {emailSaveError && (
                          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center gap-2">
                            <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                            <span>{emailSaveError}</span>
                          </div>
                        )}

                        {emailSaveSuccess && (
                          <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 flex items-center gap-2">
                            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                            <span>{emailSaveSuccess}</span>
                          </div>
                        )}

                        <div className="flex items-center justify-end gap-2 pt-2">
                          <button
                            type="button"
                            onClick={() => setShowEmailModal(false)}
                            className="px-4 py-2 rounded-xl border border-[#E5E0D5] text-xs font-semibold text-[#525B58] hover:bg-[#FAF8F4]"
                          >
                            Cancel
                          </button>
                          <button
                            type="submit"
                            disabled={isSavingEmail}
                            className="px-4 py-2 rounded-xl bg-[#065F46] hover:bg-[#08785C] text-white text-xs font-bold shadow-xs flex items-center gap-1.5"
                          >
                            <ShieldCheck className="w-4 h-4" />
                            {isSavingEmail ? 'Connecting…' : 'Connect'}
                          </button>
                        </div>
                      </form>
                    </div>
                  </div>
                )}
              </div>

              {/* Main Grid: Device Telemetry (Left) and Live Android 15 Screen (Right) */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
                <div className="lg:col-span-7 space-y-6">
                  {/* Detailed Cloud Android Specs Card */}
                  <div className="disha-card p-6 space-y-4">
                    <div className="flex items-center justify-between pb-3 border-b border-[#E5E0D5]">
                      <div>
                        <h3 className="disha-saas-heading text-base font-bold text-[#1C2120]">
                          Phone Status
                        </h3>
                        <p className="text-xs text-[#525B58]">
                          View your registered phones.
                        </p>
                      </div>
                      <span className="px-2.5 py-1 rounded-full text-[10px] font-bold bg-[#ECFDF5] text-[#065F46] border border-[#A7F3D0] flex items-center gap-1.5">
                        <span className="w-2 h-2 rounded-full bg-[#10B981] animate-pulse" />
                        {fleetQ.isError ? 'Status unavailable' : 'See phones'}
                      </span>
                    </div>

                    <div className="text-xs text-[#525B58]">Live phone status is not available yet.</div>
                  </div>

                  {/* Authorized Email Observer Section */}
                  <div className="disha-card p-6 space-y-4">
                    <div className="flex items-center justify-between pb-3 border-b border-[#E5E0D5]">
                      <div>
                        <div className="flex items-center gap-2">
                          <Mail className="w-4 h-4 text-[#065F46]" />
                          <h3 className="disha-saas-heading text-base font-bold text-[#1C2120]">
                            Payment Email
                          </h3>
                        </div>
                        <p className="text-xs text-[#525B58] mt-0.5">
                          Checks bank emails for money received.
                        </p>
                      </div>
                      <span className="px-2.5 py-1 rounded-full text-[10px] font-bold bg-[#ECFDF5] text-[#065F46] border border-[#A7F3D0]">
                        {emailObserverQ.isError ? 'Unavailable' : emailObserverQ.data?.config?.status === 'CONNECTED_MONITORING' ? 'Connected' : emailObserverQ.data?.config?.status ? 'Check connection' : 'Not connected'}
                      </span>
                    </div>

                    <div className="p-3.5 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] space-y-2 text-xs">
                      <div className="flex justify-between">
                        <span className="text-[#525B58]">Email address</span>
                        <span className="font-mono font-bold text-[#1C2120]">
                          {emailObserverQ.data?.config?.authorized_email || 'Not configured'}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-[#525B58]">Email provider</span>
                        <span className="font-medium text-[#1C2120]">
                          {emailObserverQ.data?.config?.provider ? 'Gmail' : 'Not connected'}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-[#525B58]">Access</span>
                        <span className="font-mono text-[#065F46] text-[11px]">
                          Read-only email
                        </span>
                      </div>
                    </div>

                    {/* Recent Observed Mail Notifications Table */}
                    <div>
                      <h4 className="text-xs font-bold uppercase tracking-wider text-[#525B58] mb-2.5">
                        Recent Payments Received
                      </h4>
                      <div className="space-y-2">
                        {(emailObserverQ.data?.recent_observations || []).slice(0, 3).map((em: any) => (
                          <div key={em.rrn} className="p-3 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] flex items-center justify-between text-xs">
                            <div>
                              <div className="font-bold text-[#1C2120]">Payment Received</div>
                              <div className="text-[10px] text-[#525B58] mt-0.5">
                                Sender: <span className="font-mono">{em.sender}</span> · UTR: <span className="font-mono font-semibold text-[#065F46]">{em.utr_rrn}</span>
                              </div>
                            </div>
                            <span className="px-2 py-0.5 rounded bg-white border border-[#E5E0D5] text-[10px] font-mono font-semibold text-[#065F46]">
                              ₹{(em.amount_minor / 100).toFixed(2)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>

                  {/* Live ₹1 Transaction Timeline & Corroboration Dashboard */}
                  <div className="disha-card p-6 space-y-4">
                    <div className="flex items-center justify-between pb-3 border-b border-[#E5E0D5]">
                      <div>
                        <div className="flex items-center gap-2">
                          <Activity className="w-4 h-4 text-[#065F46]" />
                          <h3 className="disha-saas-heading text-base font-bold text-[#1C2120]">
                            Payment Sessions
                          </h3>
                        </div>
                        <p className="text-xs text-[#525B58] mt-0.5">
                          Review recorded payment sessions.
                        </p>
                      </div>
                      
                    </div>

                    <div className="overflow-x-auto">
                      <table className="w-full text-xs text-left border-collapse">
                        <thead>
                          <tr className="bg-[#FAF8F4] text-[#525B58] border-b border-[#E5E0D5]">
                            <th className="py-2.5 px-3 font-semibold">Session ID</th>
                            <th className="py-2.5 px-3 font-semibold">Amount</th>
                            <th className="py-2.5 px-3 font-semibold">Receiving UPI ID</th>
                            <th className="py-2.5 px-3 font-semibold">Phone status</th>
                            <th className="py-2.5 px-3 font-semibold">Email status</th>
                            <th className="py-2.5 px-3 font-semibold">State</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#E5E0D5]">
                          {(emailObserverQ.data?.active_1inr_sessions || []).map((s: any) => (
                            <tr key={s.order_id} className="hover:bg-[#FAF8F4]/50">
                              <td className="py-2.5 px-3 font-mono font-bold text-[#1C2120]">{s.session_ref || s.order_id.slice(0, 16)}</td>
                              <td className="py-2.5 px-3 font-mono font-bold">₹{s.amount_inr}</td>
                              <td className="py-2.5 px-3 font-mono text-[#525B58]">{s.vpa}</td>
                              <td className="py-2.5 px-3">
                                <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${s.android_observation?.observed ? 'bg-emerald-100 text-emerald-800' : 'bg-gray-100 text-gray-700'}`}>
                                  {s.android_observation?.observed ? 'Received' : 'Not recorded'}
                                </span>
                              </td>
                              <td className="py-2.5 px-3">
                                <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${s.email_observation?.observed ? 'bg-emerald-100 text-emerald-800' : 'bg-gray-100 text-gray-700'}`}>
                                  {s.email_observation?.observed ? 'Matched' : 'Not recorded'}
                                </span>
                              </td>
                              <td className="py-2.5 px-3">
                                <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-bold">
                                  {s.state}
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>

                <div className="lg:col-span-5 disha-card p-6 space-y-3">
                  <h3 className="disha-saas-heading text-base font-bold">My Android Phones</h3>
                  <p className="text-xs text-[#525B58]">Registered phones</p>
                  {fleetQ.data?.fleet?.length ? <Android15PhoneViewport deviceId={fleetQ.data.fleet[0].device_id} ownerScope /> : null}
                  <DataTable data={fleetQ.data?.fleet ?? []} columns={fleetColumns} emptyMessage={fleetQ.isError ? 'Fleet unavailable.' : 'No registered devices.'} />
                </div>
              </div>
            </div>
          )}

          {/* 4. AGENT INTELLIGENCE CENTER */}
          {tab === 'agents' && (
            <div className="space-y-4">
              <OperationsInventory title="Adapter registry" nodes={adapterInventoryQ.isError?[]:(adapterInventoryQ.data?.adapters || []).map(a=>({id:a.adapter_name,label:a.adapter_name.replace(/_/g,' '),status:a.state.replace(/_/g,' '),tone:a.state==='CONNECTED'?'recorded':'attention'}))}/>
              <div className="disha-card p-6 space-y-3">
                <h2 className="disha-saas-heading text-base font-bold">Connected Services</h2>
                {adapterInventoryQ.isError ? <p>Service status unavailable.</p> : adapterInventoryQ.isLoading ? <p>Loading…</p> : !adapterInventoryQ.data?.adapters?.length ? <p>No services registered.</p> : adapterInventoryQ.data.adapters.map(a => <div key={a.adapter_name} className="border-b py-3 text-xs space-y-1"><div className="flex justify-between font-semibold"><span>{a.adapter_name}</span><span>{a.state.replace(/_/g,' ')}</span></div><div className="text-[#525B58]">Configuration: {a.configured===true?'Recorded':a.configured===false?'Not configured':'Unknown'} · Last health check: {a.last_checked?formatDateTimeIN(a.last_checked):'Not recorded'}</div></div>)}
              </div>
              <div className="disha-card p-6 space-y-3">
                <h2 className="disha-saas-heading text-base font-bold">Registered Agents</h2>
                {agentInventoryQ.isError ? <p>Agent list unavailable.</p> : agentInventoryQ.isLoading ? <p>Loading…</p> : !agentInventoryQ.data?.agents?.length ? <p>No agents registered.</p> : agentInventoryQ.data.agents.map(a => <div key={a.agent_id} className="flex justify-between border-b py-2 text-xs"><span>{a.agent_id} · {a.adapter_name}</span><span>{a.state || 'Status unavailable'}</span></div>)}
              </div>
              <div className="disha-card p-6 space-y-3">
                <h2 className="disha-saas-heading text-base font-bold">Agent Activity</h2>
                {agentJobsQ.isError ? <p>Activity unavailable.</p> : agentJobsQ.isLoading ? <p>Loading…</p> : !agentJobsQ.data?.jobs?.length ? <p>No jobs recorded.</p> : agentJobsQ.data.jobs.map(j => <div key={j.job_id} className="flex justify-between border-b py-2 text-xs"><span>{j.task_type} · {j.job_id}</span><span>{j.status}</span></div>)}
              </div>
            </div>
          )}

          {/* 5. n8n AGENTIC ORCHESTRATOR */}
          {tab === 'n8n' && (
            <div className="space-y-6">
              <OperationsInventory title="n8n workflow inventory" nodes={n8nQ.isError||!n8nQ.data?.available?[]:n8nQ.data.workflows.map((w:any)=>({id:String(w.id),label:String(w.name || w.id).slice(0,28),status:w.active?'Enabled (execution not measured)':'Disabled',tone:w.active?'recorded':'unknown'}))} emptyMessage="Workflow inventory unavailable or empty."/>
              <div className="disha-card p-6 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-3 border-b border-[#E5E0D5]">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">
                        n8n Agentic Workflow Orchestrator
                      </h2>
                      <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-[#ECFDF5] text-[#065F46] border border-[#A7F3D0] flex items-center gap-1.5 shadow-sm">
                        <span className="w-1.5 h-1.5 rounded-full bg-[#10B981] animate-pulse" />
                        {n8nQ.data?.available ? 'Inventory available' : 'Status unavailable'}
                      </span>
                    </div>
                    <p className="text-xs text-[#525B58] mt-1">
                      Event-driven workflow pipelines executing high-speed multi-tenant payment triggers, webhook callbacks, and fraud scoring.
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {n8nQ.data?.studio_url ? <a
                      href={n8nQ.data?.studio_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="px-4 py-2 rounded-xl bg-white border border-[#E5E0D5] text-xs font-bold hover:bg-[#FAF8F4] flex items-center gap-2 text-[#1C2120]"
                    >
                      <Workflow className="w-3.5 h-3.5 text-[#065F46]" />
                      Open n8n Studio
                      <ExternalLink className="w-3 h-3 text-[#525B58]" />
                    </a> : <span className="text-xs text-[#525B58]">Studio link not configured</span>}
                  </div>
                </div>

                <div className="rounded-xl border border-[#E5E0D5] p-4 text-xs text-[#1C2120]">
                  <div className="font-bold">Checkout callback allowlist</div>
                  <div className="mt-1 mb-3">{callbackQ.isError ? 'Status unavailable' : callbackQ.data?.first_party_callback_status === 'CONFIGURED' ? 'Configured - delivery not yet verified' : callbackQ.data?.first_party_callback_status === 'CONFIGURATION_REQUIRED' ? 'Configuration required' : 'Checking configuration.'}</div>
                  <div className="font-bold">External merchant callbacks</div>
                  <div className="mt-1">{callbackQ.isError ? 'Status unavailable' : callbackQ.data?.external_callback_status === 'NOT_REQUIRED' ? 'Not required - no external destination registered' : callbackQ.data?.external_callback_status === 'CONFIGURED' ? 'Destination configured - delivery not yet verified' : callbackQ.data?.external_callback_status === 'CONFIGURATION_REQUIRED' ? 'Configuration required for registered external destinations' : 'Checking configuration.'}</div>
                  <p className="mt-1 text-[#525B58]">Internal checkout and receipt status do not require an external webhook.</p>
                </div>

                {/* 4 Metric Badges */}
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                  <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                    <div className="text-[10px] uppercase font-bold text-[#525B58]">Active Pipelines</div>
                    <div className="text-xl font-bold mt-1 text-[#065F46] flex items-center gap-1.5">
                      <Workflow className="w-4 h-4" />
                      {n8nQ.data?.available ? `${n8nQ.data.total_active ?? 'Unknown'} / ${n8nQ.data.workflows.length} enabled` : 'Unavailable'}
                    </div>
                    <div className="text-[10px] text-[#525B58] mt-1">Delivery metrics not measured</div>
                  </div>
                  <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                    <div className="text-[10px] uppercase font-bold text-[#525B58]">Executions Today</div>
                    <div className="text-xl font-bold mt-1 text-[#1C2120]">
                      {n8nQ.data?.executions_today?.toLocaleString() ?? 'Unavailable'}
                    </div>
                    <div className="text-[10px] text-[#065F46] mt-1">Latency not measured</div>
                  </div>
                  <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                    <div className="text-[10px] uppercase font-bold text-[#525B58]">Success Rate</div>
                    <div className="text-xl font-bold mt-1 text-[#065F46]">
                      {n8nQ.data?.success_rate ?? 'Unavailable'}
                    </div>
                    <div className="text-[10px] text-[#525B58] mt-1">Execution results</div>
                  </div>
                  <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                    <div className="text-[10px] uppercase font-bold text-[#525B58]">Mode</div>
                    <div className="text-xl font-bold mt-1 text-[#1C2120]">Agentic</div>
                    <div className="text-[10px] text-[#065F46] mt-1">Workflow configuration</div>
                  </div>
                </div>

                {/* Workflow Cards */}
                <div className="space-y-3 pt-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#525B58]">
                    Production Orchestration Pipelines
                  </h3>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {(n8nQ.data?.workflows || []).map((w: any) => (
                      <div
                        key={w.id}
                        className="p-4 rounded-xl bg-white border border-[#E5E0D5] hover:border-[#065F46]/40 transition-all shadow-sm space-y-3"
                      >
                        <div className="flex items-start justify-between">
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="font-bold text-sm text-[#1C2120]">{w.name}</span>
                              <span className="px-2 py-0.5 rounded text-[9px] font-bold bg-[#ECFDF5] text-[#065F46] border border-[#A7F3D0]">
                                {w.active ? 'ACTIVE' : 'INACTIVE'}
                              </span>
                            </div>
                            <p className="text-xs text-[#525B58] mt-1">{w.description}</p>
                          </div>
                          <button
                            type="button"
                            onClick={() => handleTriggerWorkflow(w.id)}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold bg-[#065F46] text-white hover:bg-[#08785C] shadow-sm transition-all"
                            title="Execute real-time test run"
                          >
                            <Play className="w-3 h-3 fill-white" />
                            Run Trigger
                          </button>
                        </div>
                        <div className="grid grid-cols-3 gap-2 pt-2 border-t border-[#F3EFE6] text-[11px]">
                          <div>
                            <span className="text-[#525B58] block text-[9px] uppercase">Trigger</span>
                            <span className="font-mono font-medium text-[#1C2120]">{w.trigger || 'Webhook'}</span>
                          </div>
                          <div>
                            <span className="text-[#525B58] block text-[9px] uppercase">Executions</span>
                            <span className="font-semibold text-[#1C2120]">{w.executions_count ?? 'Unavailable'}</span>
                          </div>
                          <div>
                            <span className="text-[#525B58] block text-[9px] uppercase">Last Status</span>
                            <span className="text-[#065F46] font-semibold flex items-center gap-1">
                              <CheckCircle2 className="w-3 h-3" />
                              {w.last_status || 'SUCCESS'}
                            </span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* 6. AWS CLOUD PRODUCTION INFRASTRUCTURE */}
          {tab === 'aws' && (
            <div className="space-y-6">
              <OperationsInventory title="AWS resource inventory" nodes={(awsResourcesQ.data?.resources ?? []).map((r:any)=>({id:String(r.arn||r.resource_id),label:String(r.type||'Resource').replace('AWS::','').slice(0,28),status:String(r.name||r.resource_id)+' · '+String(r.status),tone:'recorded'}))} emptyMessage="AWS resource inventory unavailable or empty."/>
              <div className="disha-card p-6 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-3 border-b border-[#E5E0D5]">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">
                        AWS Cloud Production Infrastructure
                      </h2>
                      <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-[#ECFDF5] text-[#065F46] border border-[#A7F3D0] flex items-center gap-1.5 shadow-sm">
                        <span className="w-1.5 h-1.5 rounded-full bg-[#10B981] animate-pulse" />
                        SYDNEY (ap-southeast-2)
                      </span>
                    </div>
                    <p className="text-xs text-[#525B58] mt-1">
                      Enterprise AWS Sydney deployment. Exclusively single-environment PROD policy with multi-AZ fault tolerance.
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold px-3 py-1.5 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-[#525B58]">
                      Cloud Provider: <strong>Amazon Web Services</strong>
                    </span>
                  </div>
                </div>

                {/* 4 Infrastructure & Financial Metrics */}
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                  <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                    <div className="text-[10px] uppercase font-bold text-[#525B58]">Discovered Resources</div>
                    <div className="text-xl font-bold mt-1 text-[#065F46] flex items-center gap-1.5">
                      <Cloud className="w-4 h-4" />
                      {awsResourcesQ.data && awsResourcesQ.data.status !== 'UNAVAILABLE' ? `${(awsResourcesQ.data?.resources?.length ?? 0)} Resources` : 'Unavailable'}
                    </div>
                    <div className="text-[10px] text-[#065F46] mt-1">{awsResourcesQ.data?.status === 'PARTIAL' ? 'Partial AWS inventory' : 'Resource inventory'}</div>
                  </div>
                  <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                    <div className="text-[10px] uppercase font-bold text-[#525B58]">Month-to-date AWS Cost</div>
                    <div className="disha-tabular text-xl font-bold mt-1 text-[#1C2120]">
                      {awsMoney(awsBillingQ.data?.monthly_cost, awsBillingQ.data?.currency)}
                    </div>
                    <div className="text-[10px] text-[#065F46] mt-1 font-semibold">
                      {awsBillingQ.data?.status === 'QUERIED' ? awsBillingQ.data.period + ' · After credits: ' + awsMoney(awsBillingQ.data.credit_adjusted_cost, awsBillingQ.data.currency) : 'AWS billing not available'}
                    </div>
                  </div>
                  <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                    <div className="text-[10px] uppercase font-bold text-[#525B58]">AWS Cloud Credits</div>
                    <div className="disha-tabular text-xl font-bold mt-1 text-[#065F46]">
                      {awsMoney(awsCreditsQ.data?.remaining_credits, awsCreditsQ.data?.currency)}
                    </div>
                    <div className="text-[10px] text-[#525B58] mt-1">{awsCreditsQ.data?.plan_status && awsCreditsQ.data.plan_status + ' · '}{awsCreditsQ.data?.status === 'QUERIED' && awsCreditsQ.data?.credit_expiry ? `Plan expires ${new Date(awsCreditsQ.data.credit_expiry).toLocaleDateString('en-GB', { timeZone: 'UTC' })}` : 'Plan expiry unavailable'}</div>
                  </div>
                  <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                    <div className="text-[10px] uppercase font-bold text-[#525B58]">Fleet Architecture</div>
                    <div className="text-xl font-bold mt-1 text-[#1C2120]">ECS + RDS + CDN</div>
                    <div className="text-[10px] text-[#065F46] mt-1">{awsResourcesQ.data?.last_updated ? 'Inventory updated ' + new Date(awsResourcesQ.data.last_updated * 1000).toLocaleString() : 'Inventory sync unavailable'}</div>
                  </div>
                </div>

                {/* Resource Inventory Table */}
                <div className="space-y-3 pt-2">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#525B58]">
                    Active Cloud Infrastructure Inventory
                  </h3>
                  <div className="overflow-x-auto rounded-xl border border-[#E5E0D5]">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-[#FAF8F4] text-[#525B58] border-b border-[#E5E0D5] font-semibold uppercase text-[10px]">
                        <tr>
                          <th className="p-3">Resource Name & Target</th>
                          <th className="p-3">Type</th>
                          <th className="p-3">Region</th>
                          <th className="p-3">Status</th>
                          <th className="p-3">Telemetry / Metrics</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#E5E0D5] bg-white">
                        {(awsResourcesQ.data?.resources ?? []).map((r: any) => (
                          <tr key={r.arn || r.resource_id} className="hover:bg-[#FAF8F4]/60 transition-colors">
                            <td className="p-3">
                              <div className="font-bold text-[#1C2120]">{r.name}</div>
                              <div className="font-mono text-[10px] text-[#525B58] truncate max-w-xs">{r.arn}</div>
                            </td>
                            <td className="p-3">
                              <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-[#FAF8F4] border border-[#E5E0D5] text-[#525B58]">
                                {r.type}
                              </span>
                            </td>
                            <td className="p-3 font-mono text-[11px] text-[#525B58]">{r.region}</td>
                            <td className="p-3">
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#FAF8F4] text-[#525B58] border border-[#E5E0D5] inline-flex items-center gap-1">
                                {r.status}
                              </span>
                            </td>
                            <td className="p-3">
                              {r.metrics ? (
                                <div className="flex gap-2">
                                  {Object.entries(r.metrics).map(([k, v]) => (
                                    <span key={k} className="text-[10px] text-[#525B58]">
                                      <strong className="text-[#1C2120]">{k}:</strong> {String(v)}
                                    </span>
                                  ))}
                                </div>
                              ) : (
                                <span className="text-[10px] text-[#525B58]">Metrics unavailable</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* 7. CENTRAL FINANCIAL & UPI ROUTING INTELLIGENCE */}
          {tab === 'finance' && (
            <div className="space-y-6">
              {saUpiIntelQ.data && (
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                  <div className="disha-card p-5">
                    <div className="text-[11px] font-semibold uppercase text-[#525B58]">Attempted Volume</div>
                    <div className="disha-tabular text-xl font-bold mt-1">{formatINR(saUpiIntelQ.data.summary.attempted_volume_paise)}</div>
                  </div>
                  <div className="disha-card p-5">
                    <div className="text-[11px] font-semibold uppercase text-[#525B58]">Observed Credits</div>
                    <div className="disha-tabular text-xl font-bold mt-1">{formatINR(saUpiIntelQ.data.summary.observed_credits_paise)}</div>
                  </div>
                  <div className="disha-card p-5">
                    <div className="text-[11px] font-semibold uppercase text-[#B45309]">Pending Verification</div>
                    <div className="disha-tabular text-xl font-bold text-[#B45309] mt-1">{formatINR(saUpiIntelQ.data.summary.pending_verification_paise)}</div>
                  </div>
                  <div className="disha-card-champagne p-5">
                    <div className="text-[11px] font-semibold uppercase text-[#065F46]">Verified Collections</div>
                    <div className="disha-tabular text-xl font-extrabold text-[#065F46] mt-1">{formatINR(saUpiIntelQ.data.summary.verified_collections_paise)}</div>
                  </div>
                </div>
              )}

              <div className="disha-card p-6 space-y-3">
                <h2 className="disha-saas-heading text-base font-bold">Platform UPI Pool & Routing Audit</h2>
                <p className="text-xs text-[#525B58]">
                  UPI IDs: {saUpiIntelQ.data?.accounts?.length ?? 0} · Routing audit entries: {saUpiIntelQ.data?.rotation_log?.length ?? 0} · Central ledger rows: {(ledgerQ.data?.rows || []).length}
                </p>
              </div>
            </div>
          )}

          {/* 8. API INTELLIGENCE */}
          {tab === 'api' && (
            <div className="disha-card p-6 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="disha-saas-heading text-base font-bold">API Contract Explorer</h2>
                  <p className="text-xs text-[#525B58]">
                    {apiTelemetryQ.data ? `${apiTelemetryQ.data.endpoint_count} registered FastAPI routes` : 'Loading routes...'} · {apiTelemetryQ.data?.activity ? 'Process-local activity measured' : 'Activity unavailable'}
                  </p>
                </div>
              </div>
              {apiTelemetryQ.isError ? <p role="alert">API activity unavailable.</p> : <ApiActivityScene categories={apiTelemetryQ.data?.category_counts||{}} snapshot={apiTelemetryQ.data?.activity}/>}
              <DataTable data={apiTelemetryQ.data?.endpoints || []} columns={apiColumns} searchPlaceholder="Search /api/..." />
            </div>
          )}

          {/* 9. SECURITY */}
          {tab === 'security' && (
            <div className="disha-card p-6 space-y-3">
              <h2 className="disha-saas-heading text-base font-bold">Security & Audit Intelligence</h2>
              <p className="text-xs text-[#525B58]">
                Recorded security events: {Array.isArray(securityQ.data) ? securityQ.data.length : 'Unavailable'}.
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
                <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                  <div className="text-[10px] uppercase font-bold text-[#525B58]">Website protection</div>
                  <div className="text-sm font-bold text-[#065F46] mt-1 flex items-center gap-1.5">
                    <ShieldCheck className="w-4 h-4" />
                    Status not measured
                  </div>
                </div>
                <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                  <div className="text-[10px] uppercase font-bold text-[#525B58]">Credential Storage</div>
                  <div className="text-sm font-bold text-[#065F46] mt-1 flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4" />
                    Status not measured
                  </div>
                </div>
                <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                  <div className="text-[10px] uppercase font-bold text-[#525B58]">Phone access</div>
                  <div className="text-sm font-bold text-[#065F46] mt-1 flex items-center gap-1.5">
                    <CheckCircle2 className="w-4 h-4" />
                    Status not measured
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* 10. EMAIL OBSERVER DEDICATED VIEW */}
          {tab === 'email' && (
            <div className="space-y-6">
              <div className="disha-card p-6 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-3 border-b border-[#E5E0D5]">
                  <div>
                    <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">
                      Payment Email
                    </h2>
                    <p className="text-xs text-[#525B58]">
                      Checks bank emails for money received.
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setShowEmailModal(true)}
                      className="px-4 py-2 rounded-xl bg-white border border-[#E5E0D5] text-xs font-bold hover:bg-[#FAF8F4] flex items-center gap-2"
                    >
                      <Mail className="w-3.5 h-3.5 text-[#065F46]" />
                      Connect Email
                    </button>
                    <button
                      type="button"
                      disabled={pollingMail}
                      onClick={handlePollMail}
                      className="px-4 py-2 rounded-xl bg-[#065F46] text-white text-xs font-bold hover:bg-[#08785C] flex items-center gap-2"
                    >
                      <RotateCw className={`w-3.5 h-3.5 ${pollingMail ? 'animate-spin' : ''}`} />
                      Check for Payments
                    </button>
                  </div>
                </div>

                <div className="p-4 rounded-2xl bg-[#FAF8F4] border border-[#E5E0D5] grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                  <div>
                    <span className="text-[#525B58]">Email address</span>
                    <div className="font-mono font-bold text-[#1C2120] mt-0.5">
                      {emailObserverQ.data?.config?.authorized_email || 'Not configured'}
                    </div>
                  </div>
                  <div>
                    <span className="text-[#525B58]">Access</span>
                    <div className="font-semibold text-[#1C2120] mt-0.5">Read-only email</div>
                  </div>
                  <div>
                    <span className="text-[#525B58]">Status:</span>
                    <div className="font-bold text-[#065F46] mt-0.5 flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-[#10B981] animate-pulse" />
                      {emailObserverQ.isError ? 'Unavailable' : emailObserverQ.data?.config?.status === 'CONNECTED_MONITORING' ? 'Connected' : emailObserverQ.data?.config?.status ? 'Check connection' : 'Not connected'}
                    </div>
                  </div>
                </div>

                {pollNotice && <div role="status" className="p-3 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-xs">{pollNotice}</div>}
                <div className="text-xs text-[#525B58]">
                  Last checked: {emailObserverQ.data?.config?.last_sync_timestamp ? formatDateTimeIN(emailObserverQ.data.config.last_sync_timestamp) : 'Not recorded'}
                  {' · '}Bank sender: {emailObserverQ.data?.config?.bank_sender || 'Not configured'}
                </div>
                <div>
                  <h3 className="text-xs font-bold uppercase tracking-wider text-[#1C2120] mb-3">
                    Payments Received
                  </h3>
                  <div className="space-y-2">
                    {!(emailObserverQ.data?.recent_observations || []).length && <p className="text-xs text-[#525B58]">No bank credits recorded yet.</p>}
                    {(emailObserverQ.data?.recent_observations || []).map((obs: any) => (
                      <div key={obs.rrn} className="p-3.5 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] flex items-center justify-between text-xs">
                        <div>
                          <div className="font-bold text-[#1C2120]">Payment Received</div>
                          <div className="text-[10px] text-[#525B58] mt-0.5 font-mono">
                            Sender: {obs.sender} &bull; UTR: <strong className="text-[#065F46]">{obs.utr_rrn}</strong>
                          </div>
                        </div>
                        <div className="text-right">
                          <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-[#ECFDF5] text-[#065F46]">
                            Bank credit received
                          </span>
                          {obs.evidence_classification === "UNASSIGNED_BANK_CREDIT" && (
                            <div className="text-[10px] font-semibold mt-1">Notification: {obs.callback_status || "NOT_QUEUED"}</div>
                          )}
                          <div className="text-[10px] text-[#525B58] mt-1">{formatDateTimeIN(obs.timestamp)}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {tab === 'daace' && <DaaceHistory data={daaceQ.data} isError={daaceQ.isError} isLoading={daaceQ.isLoading} isFetching={daaceQ.isFetching} refresh={()=>{void daaceQ.refetch()}}/>}

          {tab === 'transactions' && <section className="disha-card p-6 space-y-4">
            <h2 className="disha-saas-heading text-base font-bold">Payment request history</h2>
            <p className="text-xs text-[#525B58]">Latest 100 recorded order requests. DAACE evidence is available in DAACE Operations.</p>
            {transactionHistoryQ.isError ? <p role="alert">History unavailable.</p> : transactionHistoryQ.isLoading ? <p>Loading history…</p> : !transactionHistoryQ.data?.rows.length ? <p>No order requests recorded.</p> :
              <div className="overflow-x-auto"><table className="w-full text-xs text-left"><thead><tr>{['Order','Merchant','Amount','Recorded state','Created'].map(h=><th key={h} className="p-3">{h}</th>)}</tr></thead><tbody>
                {transactionHistoryQ.data.rows.map(o=><tr key={o.id} className="border-t border-[#E5E0D5]"><td className="p-3 font-mono break-all">{o.id}</td><td className="p-3">{o.merchant}</td><td className="p-3">{formatINR(o.amount_minor)}</td><td className="p-3">{o.status}</td><td className="p-3">{formatDateTimeIN(o.created)}</td></tr>)}
              </tbody></table></div>}
            <button type="button" className="text-xs font-semibold text-[#065F46]" onClick={()=>setTab('daace')}>View DAACE history</button>
          </section>}

          {/* 12. SYSTEM AUDIT */}
          {tab === 'audit' && (
            <div className="disha-card p-6 space-y-4">
              <div className="flex items-center justify-between pb-3 border-b border-[#E5E0D5]">
                <div>
                  <h2 className="disha-saas-heading text-base font-bold text-[#1C2120]">
                    Activity Log
                  </h2>
                  <p className="text-xs text-[#525B58]">
                    Recorded account and system activity.
                  </p>
                </div>
              </div>
              <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-xs font-mono space-y-1.5 text-[#525B58]">
                {auditHistoryQ.isError ? <p role="alert">Activity unavailable.</p> : auditHistoryQ.isLoading ? <p>Loading events…</p> : !auditHistoryQ.data?.rows.length ? <p>No events recorded.</p> : auditHistoryQ.data.rows.map(e=><div key={e.id} className="flex justify-between gap-3 border-b border-[#E5E0D5] py-2"><span>{e.event}</span><span>{formatDateTimeIN(e.created)}</span></div>)}
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}
