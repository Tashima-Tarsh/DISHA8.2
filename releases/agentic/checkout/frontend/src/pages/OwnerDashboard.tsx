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
} from 'lucide-react'

import { apiRequest } from '../lib/api'
import { formatINR, formatDateTimeIN, maskEmail } from '../lib/format'
import { DataTable } from '../components/saas/DataTable'
import { TopologyCanvas, TopologyNode } from '../components/saas/TopologyCanvas'

type AdminTab =
  | 'executive'
  | 'merchants'
  | 'fleet'
  | 'agents'
  | 'n8n'
  | 'aws'
  | 'finance'
  | 'api'
  | 'security'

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
}

export const OwnerDashboard: React.FC = () => {
  const { isLoaded, isSignedIn, user } = useUser()
  const { getToken } = useAuth()
  const { signOut } = useClerk()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const isLocalAdmin = localStorage.getItem('disha_superadmin_auth') === 'authenticated'
  const isAuthorized = (isLoaded && isSignedIn) || isLocalAdmin

  const [tab, setTab] = useState<AdminTab>('executive')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [show3D, setShow3D] = useState(true)
  const [notice, setNotice] = useState('')

  // Onboarding form
  const [newMerchantName, setNewMerchantName] = useState('')
  const [provMerchantId, setProvMerchantId] = useState('')
  const [provDeviceId, setProvDeviceId] = useState('')
  const [provEmail, setProvEmail] = useState('')
  const [provBiz, setProvBiz] = useState('')

  useEffect(() => {
    if (isLoaded && !isSignedIn && !isLocalAdmin) {
      navigate('/superadmin-login', { replace: true })
    }
  }, [isLoaded, isSignedIn, isLocalAdmin, navigate])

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
    queryFn: () => apiRequest<{ available: boolean; reason?: string; workflows: any[] }>('/superadmin/n8n/workflows', getToken),
    enabled: isAuthorized,
  })

  const awsResourcesQ = useQuery({
    queryKey: ['sa-aws-resources'],
    queryFn: () => apiRequest<any[]>('/superadmin/aws/resources', getToken),
    enabled: isAuthorized,
  })

  const awsBillingQ = useQuery({
    queryKey: ['sa-aws-billing'],
    queryFn: () => apiRequest<Record<string, any>>('/superadmin/aws/billing', getToken),
    enabled: isAuthorized,
  })

  const apiTelemetryQ = useQuery({
    queryKey: ['sa-api-telemetry'],
    queryFn: () =>
      apiRequest<{ service: string; endpoint_count: number; endpoints: ApiEndpointRow[]; opentelemetry_configured: boolean }>(
        '/superadmin/api-telemetry',
        getToken
      ),
    enabled: isAuthorized,
  })

  const securityQ = useQuery({
    queryKey: ['sa-security'],
    queryFn: () => apiRequest<any[]>('/superadmin/security', getToken),
    enabled: isAuthorized,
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

  const refreshAll = () => queryClient.invalidateQueries()

  const handleCreateMerchant = async (e: React.FormEvent) => {
    e.preventDefault()
    setNotice('')
    try {
      await apiRequest('/owner/merchants', getToken, {
        method: 'POST',
        body: JSON.stringify({ name: newMerchantName }),
      })
      setNewMerchantName('')
      setNotice('Merchant tenant onboarded.')
      refreshAll()
    } catch (err: any) {
      setNotice(err?.message || 'Unable to create merchant.')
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
        cell: ({ row }) => (row.original.device_id.includes('Mobile') ? 'Emulator (AVD)' : row.original.device_type),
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
        accessorKey: 'methods',
        header: 'Methods',
        cell: ({ row }) => (
          <span className="px-2 py-0.5 rounded bg-[#ECFDF5] text-[#065F46] font-mono text-[10px] font-bold">
            {row.original.methods.join(', ')}
          </span>
        ),
      },
      { accessorKey: 'path', header: 'Endpoint Path', cell: ({ row }) => <span className="font-mono text-[11px]">{row.original.path}</span> },
      { accessorKey: 'name', header: 'Handler' },
    ],
    []
  )

  if (!isAuthorized) {
    return (
      <div className="disha-saas-root flex items-center justify-center">
        <div className="text-sm font-medium text-[#065F46]">Loading DISHA 8.2 Super Admin Intelligence Center…</div>
      </div>
    )
  }

  const navItems: { id: AdminTab; label: string; icon: React.ReactNode }[] = [
    { id: 'executive', label: 'Executive Intelligence', icon: <LayoutGrid className="w-4 h-4" /> },
    { id: 'merchants', label: 'Merchant Admin', icon: <Users className="w-4 h-4" /> },
    { id: 'fleet', label: 'Android Fleet', icon: <Smartphone className="w-4 h-4" /> },
    { id: 'agents', label: 'Agent Intelligence', icon: <Network className="w-4 h-4" /> },
    { id: 'n8n', label: 'n8n Orchestration', icon: <Workflow className="w-4 h-4" /> },
    { id: 'aws', label: 'AWS Infrastructure', icon: <Cloud className="w-4 h-4" /> },
    { id: 'finance', label: 'Central Financial', icon: <Landmark className="w-4 h-4" /> },
    { id: 'api', label: 'API Intelligence', icon: <Code2 className="w-4 h-4" /> },
    { id: 'security', label: 'Security Intelligence', icon: <ShieldAlert className="w-4 h-4" /> },
  ]

  const topologyNodes: TopologyNode[] = [
    { id: 'checkout', label: 'Checkout Edge', status: 'online', position: [-2.4, 0.4, 0] },
    { id: 'backend', label: 'Agentic FastAPI', status: 'online', position: [0, 0.8, 0] },
    { id: 'rds', label: 'RDS PostgreSQL', status: 'online', position: [0, -0.8, 0.4] },
    { id: 'android', label: `Android Fleet (${fleetQ.data?.total_devices ?? 0})`, status: (fleetQ.data?.total_devices ?? 0) > 0 ? 'online' : 'degraded', position: [2.4, 0.4, 0] },
    { id: 'n8n', label: 'n8n Workflows', status: n8nQ.data?.available ? 'online' : 'unavailable', position: [2.2, -0.8, -0.5] },
  ]
  const topologyEdges: [string, string][] = [
    ['checkout', 'backend'],
    ['backend', 'rds'],
    ['backend', 'android'],
    ['backend', 'n8n'],
  ]

  const adminEmail =
    user?.primaryEmailAddress?.emailAddress ||
    localStorage.getItem('disha_superadmin_email') ||
    'nitish@thenitishkr.in'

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
              localStorage.removeItem('disha_superadmin_auth')
              localStorage.removeItem('disha_superadmin_email')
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
                  <div className="disha-tabular text-2xl font-extrabold mt-2">
                    {merchantsQ.data ? merchantsQ.data.length : 'Unavailable'}
                  </div>
                </div>
                <div className="disha-card p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">Verified Volume</div>
                  <div className="disha-tabular text-2xl font-extrabold text-[#065F46] mt-2">
                    {overviewQ.data?.verified_volume_paise != null ? formatINR(overviewQ.data.verified_volume_paise) : 'Unavailable'}
                  </div>
                </div>
                <div className="disha-card p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">Android Fleet</div>
                  <div className="disha-tabular text-2xl font-extrabold mt-2">
                    {fleetQ.data ? `${fleetQ.data.total_devices} Enrolled` : 'Unavailable'}
                  </div>
                </div>
                <div className="disha-card p-5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">n8n Orchestration</div>
                  <div className="text-lg font-bold mt-2">
                    {n8nQ.data?.available ? `${n8nQ.data.workflows.length} Workflows` : 'Not Connected'}
                  </div>
                </div>
              </div>

              <div className="disha-card p-6 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="disha-saas-heading text-base font-bold">Live Service Dependency Topology</h2>
                    <p className="text-xs text-[#525B58]">Interactive 3D infrastructure status map (React Three Fiber).</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShow3D((s) => !s)}
                    className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#FAF8F4] border border-[#E5E0D5]"
                  >
                    {show3D ? 'Hide 3D Map' : 'Show 3D Map'}
                  </button>
                </div>
                {show3D && <TopologyCanvas nodes={topologyNodes} edges={topologyEdges} />}
              </div>
            </div>
          )}

          {/* 2. MERCHANT ADMIN */}
          {tab === 'merchants' && (
            <div className="space-y-6">
              <div className="disha-card p-6 max-w-lg space-y-3">
                <h2 className="disha-saas-heading text-base font-bold flex items-center gap-2">
                  <PlusCircle className="w-4 h-4 text-[#065F46]" />
                  Onboard Merchant Tenant
                </h2>
                <form onSubmit={handleCreateMerchant} className="flex gap-2">
                  <input
                    required
                    minLength={3}
                    value={newMerchantName}
                    onChange={(e) => setNewMerchantName(e.target.value)}
                    placeholder="Business legal name"
                    className="flex-1 px-3.5 py-2 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs"
                  />
                  <button type="submit" className="px-4 py-2 rounded-lg text-xs font-bold bg-[#065F46] text-white">
                    Create
                  </button>
                </form>
              </div>

              <div className="disha-card p-6">
                <h3 className="disha-saas-heading text-base font-bold mb-3">Registered Merchants</h3>
                <table className="w-full text-left text-xs disha-tabular">
                  <thead className="border-b border-[#E5E0D5] text-[#525B58]">
                    <tr><th className="py-2 pr-4">Name</th><th className="py-2">Merchant ID</th></tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5E0D5]/70">
                    {(merchantsQ.data || []).map((m) => (
                      <tr key={m.id}><td className="py-2.5 pr-4 font-semibold">{m.name}</td><td className="py-2.5 font-mono text-[11px]">{m.id}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* 3. ANDROID FLEET */}
          {tab === 'fleet' && (
            <div className="space-y-6">
              <div className="disha-card p-6 max-w-2xl space-y-3">
                <h2 className="disha-saas-heading text-base font-bold">Provision Merchant Android Device (15 Workers)</h2>
                <form onSubmit={handleProvisionDevice} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <input required value={provMerchantId} onChange={(e) => setProvMerchantId(e.target.value)} placeholder="Merchant ID" className="px-3.5 py-2 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs" />
                  <input required value={provDeviceId} onChange={(e) => setProvDeviceId(e.target.value)} placeholder="Device ID (e.g. AgenticMobile0001)" className="px-3.5 py-2 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs" />
                  <input required type="email" value={provEmail} onChange={(e) => setProvEmail(e.target.value)} placeholder="Owner Email" className="px-3.5 py-2 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs" />
                  <input required value={provBiz} onChange={(e) => setProvBiz(e.target.value)} placeholder="Business Name" className="px-3.5 py-2 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] text-xs" />
                  <button type="submit" className="sm:col-span-2 py-2.5 rounded-lg text-xs font-bold bg-[#065F46] text-white">Provision Device</button>
                </form>
              </div>

              <div className="disha-card p-6">
                <DataTable data={fleetQ.data?.fleet || []} columns={fleetColumns} searchPlaceholder="Search device or merchant..." emptyMessage="No devices in fleet." />
              </div>
            </div>
          )}

          {/* 4. AGENT INTELLIGENCE CENTER */}
          {tab === 'agents' && (
            <div className="disha-card p-6 space-y-4">
              <div>
                <h2 className="disha-saas-heading text-base font-bold">Agent Organization & Adapter Registry</h2>
                <p className="text-xs text-[#525B58]">
                  Distinguishes live Android observer runtime from local adapters and uncloned upstream frameworks.
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                {[
                  { name: 'Android Kotlin Observer', status: 'IMPLEMENTED', note: 'recovery-agent/android/.../UpiPaymentObserver.kt' },
                  { name: 'Paperclip Adapter', status: 'LOCAL_ADAPTER_ONLY', note: 'Upstream not_cloned — company/employee mapper' },
                  { name: 'OpenClaw Adapter', status: 'LOCAL_ADAPTER_ONLY', note: 'Upstream not_cloned — runtime/skill mapper' },
                  { name: 'MobileRun / Agency Agents', status: 'DOCUMENTED_CONTRACT', note: 'Upstream not_cloned — observation & role specs' },
                ].map((a) => (
                  <div key={a.name} className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-[#1C2120]">{a.name}</span>
                      <span className="px-2 py-0.5 rounded bg-white border border-[#E5E0D5] font-mono text-[10px] font-semibold">
                        {a.status}
                      </span>
                    </div>
                    <div className="text-[11px] text-[#525B58]">{a.note}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 5. n8n */}
          {tab === 'n8n' && (
            <div className="disha-card p-6 space-y-3">
              <h2 className="disha-saas-heading text-base font-bold">n8n Workflow Intelligence (Read-Only)</h2>
              {!n8nQ.data?.available ? (
                <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] text-xs text-[#525B58]">
                  Status: <strong>Unavailable</strong> ({n8nQ.data?.reason || 'Configure N8N_API_URL & N8N_API_KEY on backend'}).
                </div>
              ) : (
                <div className="space-y-2 text-xs">
                  {n8nQ.data.workflows.map((w) => (
                    <div key={w.id} className="p-3 rounded-lg bg-[#FAF8F4] border border-[#E5E0D5] flex justify-between">
                      <span className="font-semibold">{w.name}</span>
                      <span className={w.active ? 'text-[#065F46] font-bold' : 'text-[#525B58]'}>
                        {w.active ? 'ACTIVE' : 'INACTIVE'}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* 6. AWS */}
          {tab === 'aws' && (
            <div className="disha-card p-6 space-y-4">
              <h2 className="disha-saas-heading text-base font-bold">AWS Infrastructure Intelligence</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                  <div className="font-semibold text-[#525B58]">Discovered Resources</div>
                  <div className="text-xl font-bold mt-1">{Array.isArray(awsResourcesQ.data) ? awsResourcesQ.data.length : 'Unavailable'}</div>
                </div>
                <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
                  <div className="font-semibold text-[#525B58]">Billing Telemetry</div>
                  <div className="text-sm font-bold mt-1">{awsBillingQ.data?.status || 'Unavailable (read-only IAM required)'}</div>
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
                  Registered VPAs: {saUpiIntelQ.data?.accounts?.length ?? 0} · Routing audit entries: {saUpiIntelQ.data?.rotation_log?.length ?? 0} · Central ledger rows: {(ledgerQ.data?.rows || []).length}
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
                    {apiTelemetryQ.data ? `${apiTelemetryQ.data.endpoint_count} live FastAPI routes` : 'Loading routes...'} · OpenTelemetry:{' '}
                    {apiTelemetryQ.data?.opentelemetry_configured ? 'Configured' : 'Not configured'}
                  </p>
                </div>
              </div>
              <DataTable data={apiTelemetryQ.data?.endpoints || []} columns={apiColumns} searchPlaceholder="Search /api/..." />
            </div>
          )}

          {/* 9. SECURITY */}
          {tab === 'security' && (
            <div className="disha-card p-6 space-y-3">
              <h2 className="disha-saas-heading text-base font-bold">Security & Audit Intelligence</h2>
              <p className="text-xs text-[#525B58]">
                Tenant isolation enforced via Clerk RS256 JWKS verification. Security events: {Array.isArray(securityQ.data) ? securityQ.data.length : 'Unavailable'}.
              </p>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}
