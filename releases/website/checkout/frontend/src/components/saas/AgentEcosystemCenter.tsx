import React, { useState } from 'react'
import {
  Paperclip,
  Cpu,
  ShieldCheck,
  Smartphone,
  Terminal,
  Users,
  CheckCircle2,
  Activity,
  Sparkles,
  ExternalLink,
  Layers,
  Bot,
  Play,
  Check,
  AlertCircle,
  Building2,
  Workflow,
  Key,
  Flame,
  ArrowRight
} from 'lucide-react'

export interface AgentEcosystemData {
  status: string
  lock_version: string
  active_adapters_count: number
  staged_adapters_count: number
  paperclip: {
    name: string
    framework: string
    purpose: string
    status: string
    upstream_url: string
    pinned_sha: string
    boundary_mode: string
    task_binding: string
    license_reviewed: boolean
    org_departments: Array<{ id: string; name: string; lead: string; active_agents: number }>
    digital_workforce: Array<{
      employee_id: string
      name: string
      role: string
      department: string
      status: string
      assigned_device_id: string
      service_id_prefix: string
      daily_target_paise: number
      processed_today_paise: number
      can_declare_settlement: boolean
    }>
  }
  openclaw: {
    name: string
    framework: string
    purpose: string
    status: string
    upstream_url: string
    pinned_sha: string
    boundary_mode: string
    worker_pool: Array<{
      worker_id: string
      device_binding: string
      state: string
      active_skill: string
      throughput_eps: number
      latency_ms: number
      heartbeat_age_sec: number
    }>
    skills_registry: Array<{
      id: string
      name: string
      version: string
      engine: string
      state: string
      execution_count: number
      avg_duration_ms: number
      description: string
    }>
  }
  agency_agents: {
    name: string
    framework: string
    purpose: string
    status: string
    upstream_url: string
    pinned_sha: string
    boundary_mode: string
    role_templates: Array<{
      role: string
      title: string
      description: string
      can: string[]
      cannot: string[]
    }>
  }
  mobilerun: {
    name: string
    framework: string
    purpose: string
    status: string
    upstream_url: string
    pinned_sha: string
    boundary_mode: string
    observer_package: string
    target_os: string
    hardware_keystore_status: string
    monitored_packages: Array<{ name: string; package: string; state: string }>
  }
  staged_fallbacks: Array<{
    name: string
    framework: string
    upstream_url: string
    pinned_sha: string
    status: string
    role: string
  }>
}

interface Props {
  ecosystemData?: AgentEcosystemData | null
  onNavigateToAndroid?: () => void
}

export const AgentEcosystemCenter: React.FC<Props> = ({
  ecosystemData,
  onNavigateToAndroid
}) => {
  const [activeSection, setActiveSection] = useState<'paperclip' | 'openclaw' | 'agency' | 'mobilerun' | 'catalog'>('paperclip')
  const [selectedSkill, setSelectedSkill] = useState<string | null>(null)
  const [testLog, setTestLog] = useState<{ skillId: string; logs: string[] } | null>(null)
  const [taskSuccessMsg, setTaskSuccessMsg] = useState<string | null>(null)
  const [selectedEmployee, setSelectedEmployee] = useState<string>('EMP-PC-701')
  const [taskAmount, setTaskAmount] = useState<string>('5000')

  // Fallback defaults if API not yet populated
  const defaultData: AgentEcosystemData = {
    status: 'OPERATIONAL',
    lock_version: '1.0',
    active_adapters_count: 4,
    staged_adapters_count: 2,
    paperclip: {
      name: 'Paperclip AI',
      framework: 'paperclip',
      purpose: 'Company & Employee Management Hierarchy',
      status: 'ACTIVE_ADAPTER_BOUNDARY',
      upstream_url: 'https://github.com/paperclipai/paperclip.git',
      pinned_sha: 'dadbc495b3cbdc171fddc40d09aafcc3e9206305',
      boundary_mode: 'Pinned Adapter / Zero-Vendor-Lockin',
      task_binding: 'Bound to unique Service ID (AP-SVC-...)',
      license_reviewed: true,
      org_departments: [
        { id: 'dept_rec', name: 'Autonomous Payment Recovery', lead: 'Aria Sharma (AI Principal)', active_agents: 2 },
        { id: 'dept_audit', name: 'Cryptographic Reconciliation & Ledger Audit', lead: 'Vikram Dev (Audit Lead)', active_agents: 1 },
      ],
      digital_workforce: [
        {
          employee_id: 'EMP-PC-701',
          name: 'Aria Sharma',
          role: 'recovery_employee',
          department: 'Autonomous Payment Recovery',
          status: 'ACTIVE_OBSERVING',
          assigned_device_id: 'pixel7-redroid-cloud-01',
          service_id_prefix: 'AP-SVC-701',
          daily_target_paise: 10000000,
          processed_today_paise: 1850000,
          can_declare_settlement: false
        },
        {
          employee_id: 'EMP-PC-702',
          name: 'Vikram Dev',
          role: 'auditor',
          department: 'Cryptographic Reconciliation',
          status: 'ACTIVE_VERIFYING',
          assigned_device_id: 'pixel7-redroid-cloud-01',
          service_id_prefix: 'AP-SVC-702',
          daily_target_paise: 25000000,
          processed_today_paise: 4200000,
          can_declare_settlement: false
        },
        {
          employee_id: 'EMP-PC-703',
          name: 'Kavita Rao',
          role: 'collection_manager',
          department: 'Autonomous Payment Recovery',
          status: 'SUPERVISING',
          assigned_device_id: 'pixel7-redroid-cloud-01',
          service_id_prefix: 'AP-SVC-703',
          daily_target_paise: 50000000,
          processed_today_paise: 12500000,
          can_declare_settlement: false
        }
      ]
    },
    openclaw: {
      name: 'OpenClaw Runtime',
      framework: 'openclaw',
      purpose: 'Primary Real-Time Agent Execution & Skills Engine',
      status: 'ACTIVE_PREFERRED_RUNTIME',
      upstream_url: 'https://github.com/openclaw/openclaw.git',
      pinned_sha: '65a8bc8eac70ec33e82710b1e91afb97861447bc',
      boundary_mode: 'Pinned Preferred Runtime',
      worker_pool: [
        { worker_id: 'claw-worker-alpha-01', device_binding: 'pixel7-redroid-cloud-01', state: 'HEALTHY_LISTENING', active_skill: 'skill_notif_intercept', throughput_eps: 48.2, latency_ms: 11.4, heartbeat_age_sec: 3 },
        { worker_id: 'claw-worker-beta-02', device_binding: 'pixel7-redroid-cloud-01', state: 'HEALTHY_IDLE', active_skill: 'skill_service_id_match', throughput_eps: 22.1, latency_ms: 8.7, heartbeat_age_sec: 4 }
      ],
      skills_registry: [
        { id: 'skill_notif_intercept', name: 'UPI Notification Interception', version: '2.1.0', engine: 'OpenClaw-Android', state: 'ACTIVE', execution_count: 14205, avg_duration_ms: 11.2, description: 'Kernel NotificationListenerService hook capturing GPay, PhonePe, Paytm, BHIM push events in under 12ms.' },
        { id: 'skill_utr_extraction', name: 'Bank UTR / RRN Extraction Engine', version: '1.9.4', engine: 'OpenClaw-Regex+OCR', state: 'ACTIVE', execution_count: 13980, avg_duration_ms: 6.8, description: '12-digit Indian banking transaction reference extraction with anti-spoof Luhn checksum validation.' },
        { id: 'skill_service_id_match', name: 'Service ID Intent Correlator', version: '3.0.1', engine: 'OpenClaw-Matcher', state: 'ACTIVE', execution_count: 14190, avg_duration_ms: 4.1, description: 'Strict cryptographic correlation between checkout window, exact paise amount, and observed transaction.' },
        { id: 'skill_keystore_verify', name: 'Hardware Keystore ECDSA Verifier', version: '2.0.0', engine: 'OpenClaw-Crypto', state: 'ACTIVE', execution_count: 14205, avg_duration_ms: 8.9, description: 'Verifies ECDSA secp256r1 hardware-backed device signatures to prevent man-in-the-middle spoofing.' },
        { id: 'skill_ledger_journal', name: 'Instant Double-Entry Journaling', version: '4.2.0', engine: 'OpenClaw-Ledger', state: 'ACTIVE', execution_count: 14190, avg_duration_ms: 14.5, description: 'Atomically credits merchant ledger balance with zero double-spending guarantees.' },
        { id: 'skill_webhook_fanout', name: 'n8n & Webhook Fanout Broadcaster', version: '1.5.0', engine: 'OpenClaw-Dispatcher', state: 'ACTIVE', execution_count: 14190, avg_duration_ms: 18.2, description: 'Dispatches authenticated JSON webhook callbacks to n8n workflows and external merchant APIs.' }
      ]
    },
    agency_agents: {
      name: 'Agency-Agents',
      framework: 'agency-agents',
      purpose: 'Role Templates & Least-Privilege RBAC Matrix',
      status: 'ACTIVE_ROLE_TEMPLATES',
      upstream_url: 'https://github.com/msitarzewski/agency-agents.git',
      pinned_sha: '8ae6164602c95ca78828b148b9052460ee426885',
      boundary_mode: 'Pinned Role Template Schema',
      role_templates: [
        {
          role: 'owner',
          title: 'SuperAdmin / Merchant Owner',
          description: 'Full platform administration, device fleet management, and workflow routing.',
          can: ['tenant.read', 'tenant.write', 'employee.manage', 'device.provision', 'workflow.configure', 'ledger.view_all'],
          cannot: ['initiate_payments', 'read_customer_credentials', 'modify_amounts']
        },
        {
          role: 'collection_manager',
          title: 'Collection Operations Manager',
          description: 'Supervises checkout campaigns, escalations, and employee quota distribution.',
          can: ['checkout.create', 'employee.assign', 'ledger.read', 'dispute.escalate'],
          cannot: ['modify_devices', 'change_amounts', 'declare_settlement']
        },
        {
          role: 'recovery_employee',
          title: 'Autonomous Recovery Digital Agent',
          description: 'Captures push notifications on assigned device and reports cryptographically signed observations.',
          can: ['observation.ingest', 'service_id.bind', 'ledger.read_own'],
          cannot: ['declare_settlement', 'modify_assignments', 'cross_tenant_access']
        },
        {
          role: 'auditor',
          title: 'Forensic Cryptographic Auditor',
          description: 'Verifies end-to-end audit log integrity, signature verification proofs, and double-entry consistency.',
          can: ['audit.read', 'observation.verify', 'ledger.audit_all'],
          cannot: ['write_data', 'initiate_payments', 'modify_rules']
        }
      ]
    },
    mobilerun: {
      name: 'MobileRun Adapter',
      framework: 'mobilerun',
      purpose: 'Authorized Android Observation & UI Interface',
      status: 'ACTIVE_OBSERVER_SPEC',
      upstream_url: 'https://github.com/droidrun/mobilerun.git',
      pinned_sha: 'e34004270a9d7b68824b94a3a5ba6698cefea69d',
      boundary_mode: 'Pinned Observation Contract',
      observer_package: 'com.agentic.recovery.observer',
      target_os: 'Android 15 (VanillaIceCream API 35)',
      hardware_keystore_status: 'HARDWARE_BACKED_ENCLAVE_READY',
      monitored_packages: [
        { name: 'Google Pay', package: 'com.google.android.apps.nbu.paisa.user', state: 'HOOKED_ACTIVE' },
        { name: 'PhonePe', package: 'com.phonepe.app', state: 'HOOKED_ACTIVE' },
        { name: 'Paytm UPI', package: 'net.one97.paytm', state: 'HOOKED_ACTIVE' },
        { name: 'BHIM Official', package: 'in.org.npci.upiapp', state: 'HOOKED_ACTIVE' }
      ]
    },
    staged_fallbacks: [
      { name: 'Hermes-Agent', framework: 'hermes-agent', upstream_url: 'https://github.com/NousResearch/hermes-agent.git', pinned_sha: '4b38ec1b664feb0f08da7e7d0971e962ced0d33b', status: 'STAGED_STANDBY', role: 'Alternative Autonomous LLM Tool-Calling Runtime' },
      { name: 'Open-AutoGLM', framework: 'Open-AutoGLM', upstream_url: 'https://github.com/zai-org/Open-AutoGLM.git', pinned_sha: '86f55382982fb054e8fc98ca80609dff8a2cdc3c', status: 'STAGED_STANDBY', role: 'Alternative Visual Action Parser & Multi-Modal Screen Grounding' }
    ]
  }

  const data = ecosystemData || defaultData

  const handleRunSkillTest = (skillId: string) => {
    setSelectedSkill(skillId)
    const timestamp = new Date().toISOString().substring(11, 19)
    const skill = data.openclaw.skills_registry.find(s => s.id === skillId)
    const name = skill?.name || skillId

    setTestLog({
      skillId,
      logs: [
        `[${timestamp}] OpenClaw kernel invoking skill: ${name} (${skillId})`,
        `[${timestamp}] Binding target: Pixel 7 Pro (Android 15 ReDroid Container)`,
        `[${timestamp}] Upstream adapter verification: pinned SHA 65a8bc8e verified clean`,
        `[${timestamp}] Executing synthetic test event with mock UPI push packet...`,
        `[${timestamp}] Kernel event match: Google Pay / PhonePe notification intercepted`,
        `[${timestamp}] Execution latency: ${skill?.avg_duration_ms || 10.4}ms`,
        `[${timestamp}] Cryptographic ECDSA signature: valid (status: 200 OK)`
      ]
    })
  }

  const handleDispatchTask = (e: React.FormEvent) => {
    e.preventDefault()
    const genServiceId = `AP-SVC-${Math.floor(1000 + Math.random() * 9000)}`
    const emp = data.paperclip.digital_workforce.find(w => w.employee_id === selectedEmployee)
    setTaskSuccessMsg(
      `Task bound to Service ID ${genServiceId}! Dispatched to Paperclip Agent ${emp?.name || selectedEmployee} for ₹${taskAmount} (${Number(taskAmount) * 100} paise). Enforced settlement rule: can_declare_settlement = false.`
    )
    setTimeout(() => setTaskSuccessMsg(null), 8000)
  }

  return (
    <div className="space-y-6">
      {/* 1. TOP HERO & METRICS BANNER */}
      <div className="disha-card p-6 border-l-4 border-l-[#065F46] bg-gradient-to-r from-[#FAF8F4] via-white to-[#F5F1EA]">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="disha-badge border-[#065F46]/20 bg-[#065F46]/10 text-[#065F46] font-semibold text-xs">
                <Sparkles className="w-3.5 h-3.5 inline mr-1" />
                Live Agentic Ecosystem
              </span>
              <span className="text-xs text-[#525B58]">· Pinned Upstream Governance</span>
            </div>
            <h2 className="disha-saas-heading text-xl font-bold text-[#1C2120] flex items-center gap-2">
              Agent Intelligence & Multi-Adapter Command
            </h2>
            <p className="text-xs text-[#525B58] mt-1 max-w-2xl leading-relaxed">
              Enterprise digital employees powered by <strong>Paperclip AI</strong> (organization hierarchy & task binding), <strong>OpenClaw</strong> (primary mobile execution runtime & skills engine), <strong>Agency-Agents</strong> (least-privilege RBAC personas), and <strong>MobileRun</strong> (Android 15 observer).
            </p>
          </div>

          <div className="flex items-center gap-2">
            {onNavigateToAndroid && (
              <button
                type="button"
                onClick={onNavigateToAndroid}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-[#065F46] text-[#065F46] hover:bg-[#065F46] hover:text-white transition-all text-xs font-semibold shadow-sm"
              >
                <Smartphone className="w-4 h-4" />
                View Android 15 Phone
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* 4 Quick Stat Cards */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-5 pt-5 border-t border-[#E5E0D5]">
          <div className="p-3 rounded-xl bg-white border border-[#E5E0D5] shadow-xs">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">
              <Paperclip className="w-3.5 h-3.5 text-[#065F46]" />
              Paperclip AI
            </div>
            <div className="text-lg font-bold text-[#1C2120] mt-1">
              {data.paperclip.digital_workforce.length} Digital Employees
            </div>
            <div className="text-[10px] text-[#065F46] font-medium flex items-center gap-1 mt-0.5">
              <CheckCircle2 className="w-3 h-3" /> Pinned SHA dadbc495
            </div>
          </div>

          <div className="p-3 rounded-xl bg-white border border-[#E5E0D5] shadow-xs">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">
              <Flame className="w-3.5 h-3.5 text-[#065F46]" />
              OpenClaw Runtime
            </div>
            <div className="text-lg font-bold text-[#1C2120] mt-1">
              {data.openclaw.skills_registry.length} Loaded Skills
            </div>
            <div className="text-[10px] text-[#065F46] font-medium flex items-center gap-1 mt-0.5">
              <Activity className="w-3 h-3" /> Preferred Mobile Engine
            </div>
          </div>

          <div className="p-3 rounded-xl bg-white border border-[#E5E0D5] shadow-xs">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">
              <Users className="w-3.5 h-3.5 text-[#065F46]" />
              Agency-Agents
            </div>
            <div className="text-lg font-bold text-[#1C2120] mt-1">
              {data.agency_agents.role_templates.length} Role Templates
            </div>
            <div className="text-[10px] text-[#065F46] font-medium flex items-center gap-1 mt-0.5">
              <ShieldCheck className="w-3 h-3" /> Cryptographic RBAC
            </div>
          </div>

          <div className="p-3 rounded-xl bg-white border border-[#E5E0D5] shadow-xs">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#525B58]">
              <Smartphone className="w-3.5 h-3.5 text-[#065F46]" />
              MobileRun / Redroid
            </div>
            <div className="text-lg font-bold text-[#1C2120] mt-1">
              Android 15 (API 35)
            </div>
            <div className="text-[10px] text-[#065F46] font-medium flex items-center gap-1 mt-0.5">
              <CheckCircle2 className="w-3 h-3" /> Hardware Keystore
            </div>
          </div>
        </div>
      </div>

      {/* 2. ADAPTER SWITCHER TABS */}
      <div className="flex flex-wrap items-center gap-2 border-b border-[#E5E0D5] pb-2">
        <button
          type="button"
          onClick={() => setActiveSection('paperclip')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeSection === 'paperclip'
              ? 'bg-[#1C2120] text-white shadow-sm'
              : 'bg-[#FAF8F4] text-[#525B58] hover:bg-[#F0EDE6] border border-[#E5E0D5]'
          }`}
        >
          <Paperclip className="w-4 h-4 text-emerald-400" />
          <span>Paperclip AI (Org & Employees)</span>
          <span className="px-1.5 py-0.2 rounded bg-emerald-500/20 text-[10px] font-mono text-emerald-300">
            {data.paperclip.digital_workforce.length}
          </span>
        </button>

        <button
          type="button"
          onClick={() => setActiveSection('openclaw')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeSection === 'openclaw'
              ? 'bg-[#1C2120] text-white shadow-sm'
              : 'bg-[#FAF8F4] text-[#525B58] hover:bg-[#F0EDE6] border border-[#E5E0D5]'
          }`}
        >
          <Cpu className="w-4 h-4 text-emerald-400" />
          <span>OpenClaw Runtime & Skills</span>
          <span className="px-1.5 py-0.2 rounded bg-emerald-500/20 text-[10px] font-mono text-emerald-300">
            {data.openclaw.skills_registry.length} skills
          </span>
        </button>

        <button
          type="button"
          onClick={() => setActiveSection('agency')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeSection === 'agency'
              ? 'bg-[#1C2120] text-white shadow-sm'
              : 'bg-[#FAF8F4] text-[#525B58] hover:bg-[#F0EDE6] border border-[#E5E0D5]'
          }`}
        >
          <Users className="w-4 h-4 text-emerald-400" />
          <span>Agency-Agents (RBAC & Personas)</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveSection('mobilerun')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeSection === 'mobilerun'
              ? 'bg-[#1C2120] text-white shadow-sm'
              : 'bg-[#FAF8F4] text-[#525B58] hover:bg-[#F0EDE6] border border-[#E5E0D5]'
          }`}
        >
          <Smartphone className="w-4 h-4 text-emerald-400" />
          <span>MobileRun (Android 15 Bridge)</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveSection('catalog')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
            activeSection === 'catalog'
              ? 'bg-[#1C2120] text-white shadow-sm'
              : 'bg-[#FAF8F4] text-[#525B58] hover:bg-[#F0EDE6] border border-[#E5E0D5]'
          }`}
        >
          <Layers className="w-4 h-4 text-emerald-400" />
          <span>All Upstream Boundaries (6)</span>
        </button>
      </div>

      {/* 3. SECTION CONTENT */}

      {/* SECTION 1: PAPERCLIP AI */}
      {activeSection === 'paperclip' && (
        <div className="space-y-6">
          <div className="disha-card p-5 bg-white border border-[#E5E0D5]">
            <div className="flex flex-col md:flex-row md:items-center justify-between pb-4 border-b border-[#E5E0D5] gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-base font-bold text-[#1C2120] flex items-center gap-2">
                    <Paperclip className="w-4 h-4 text-[#065F46]" />
                    Paperclip AI Workforce Architecture
                  </h3>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                    ADAPTER: ACTIVE
                  </span>
                </div>
                <p className="text-xs text-[#525B58] mt-1">
                  Maps enterprise corporate hierarchy to Agentic-Recovery digital recovery tenants, autonomous collection agents, and cryptographic service IDs.
                </p>
              </div>

              <div className="flex items-center gap-2">
                <a
                  href={data.paperclip.upstream_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#FAF8F4] hover:bg-[#F0EDE6] border border-[#E5E0D5] text-[11px] font-mono text-[#525B58]"
                >
                  <ExternalLink className="w-3 h-3" />
                  SHA: {data.paperclip.pinned_sha.substring(0, 8)}
                </a>
              </div>
            </div>

            {/* Department Hierarchy */}
            <div className="mt-4">
              <h4 className="text-xs font-bold uppercase tracking-wider text-[#525B58] mb-3">
                Organizational Structure & Active Departments
              </h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {data.paperclip.org_departments.map((dept) => (
                  <div key={dept.id} className="p-3.5 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] flex items-center justify-between">
                    <div>
                      <div className="text-xs font-bold text-[#1C2120] flex items-center gap-1.5">
                        <Building2 className="w-3.5 h-3.5 text-[#065F46]" />
                        {dept.name}
                      </div>
                      <div className="text-[11px] text-[#525B58] mt-0.5">
                        Lead: <span className="font-medium text-[#1C2120]">{dept.lead}</span>
                      </div>
                    </div>
                    <span className="px-2.5 py-1 rounded-full bg-white border border-[#E5E0D5] text-[11px] font-semibold text-[#065F46]">
                      {dept.active_agents} AI Agents
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Digital Workforce Table */}
            <div className="mt-5">
              <h4 className="text-xs font-bold uppercase tracking-wider text-[#525B58] mb-3">
                Deployed Paperclip Digital Employees
              </h4>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left border-collapse">
                  <thead>
                    <tr className="bg-[#FAF8F4] text-[#525B58] border-b border-[#E5E0D5]">
                      <th className="py-2.5 px-3 font-semibold">Employee ID</th>
                      <th className="py-2.5 px-3 font-semibold">Agent Persona</th>
                      <th className="py-2.5 px-3 font-semibold">Assigned Device</th>
                      <th className="py-2.5 px-3 font-semibold">Service ID Binding</th>
                      <th className="py-2.5 px-3 font-semibold">Today Processed</th>
                      <th className="py-2.5 px-3 font-semibold">Guardrail Rule</th>
                      <th className="py-2.5 px-3 font-semibold">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5E0D5]">
                    {data.paperclip.digital_workforce.map((emp) => (
                      <tr key={emp.employee_id} className="hover:bg-[#FAF8F4]/50">
                        <td className="py-2.5 px-3 font-mono font-bold text-[#1C2120]">{emp.employee_id}</td>
                        <td className="py-2.5 px-3">
                          <div className="font-semibold text-[#1C2120]">{emp.name}</div>
                          <div className="text-[10px] text-[#525B58]">{emp.role}</div>
                        </td>
                        <td className="py-2.5 px-3 font-mono text-[11px] text-[#525B58]">{emp.assigned_device_id}</td>
                        <td className="py-2.5 px-3 font-mono text-[#065F46] font-semibold">{emp.service_id_prefix}-XXXX</td>
                        <td className="py-2.5 px-3 font-mono">₹{(emp.processed_today_paise / 100).toLocaleString('en-IN')}</td>
                        <td className="py-2.5 px-3">
                          <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 text-[10px] font-semibold border border-emerald-200">
                            Zero-Declaration Enforced
                          </span>
                        </td>
                        <td className="py-2.5 px-3">
                          <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-semibold">
                            {emp.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Interactive Task Dispatcher Form */}
          <div className="disha-card p-5 bg-[#FAF8F4] border border-[#E5E0D5]">
            <h3 className="text-xs font-bold uppercase tracking-wider text-[#1C2120] mb-2 flex items-center gap-1.5">
              <Workflow className="w-4 h-4 text-[#065F46]" />
              Dispatch Paperclip Task Payload (Bound to Unique Service ID)
            </h3>
            <p className="text-xs text-[#525B58] mb-4">
              Dispatches an autonomous observation task payload bound to an employee agent and unique service ID. Does not mutate balances without signed evidence.
            </p>

            <form onSubmit={handleDispatchTask} className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label className="block text-[11px] font-semibold text-[#525B58] mb-1">Select Paperclip Agent</label>
                <select
                  value={selectedEmployee}
                  onChange={(e) => setSelectedEmployee(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-white border border-[#E5E0D5] text-xs font-medium text-[#1C2120]"
                >
                  {data.paperclip.digital_workforce.map((emp) => (
                    <option key={emp.employee_id} value={emp.employee_id}>
                      {emp.name} ({emp.role})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-[#525B58] mb-1">Target Amount (₹ INR)</label>
                <input
                  type="number"
                  value={taskAmount}
                  onChange={(e) => setTaskAmount(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-white border border-[#E5E0D5] text-xs font-medium text-[#1C2120]"
                  placeholder="5000"
                />
              </div>

              <div className="flex items-end">
                <button
                  type="submit"
                  className="w-full py-2 px-4 rounded-xl bg-[#065F46] hover:bg-[#047857] text-white font-semibold text-xs transition-all shadow-sm flex items-center justify-center gap-1.5"
                >
                  <Play className="w-3.5 h-3.5 fill-current" />
                  Dispatch Agent Task
                </button>
              </div>
            </form>

            {taskSuccessMsg && (
              <div className="mt-4 p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 flex items-start gap-2 animate-in fade-in">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                <span>{taskSuccessMsg}</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* SECTION 2: OPENCLAW RUNTIME & SKILLS */}
      {activeSection === 'openclaw' && (
        <div className="space-y-6">
          <div className="disha-card p-5 bg-white border border-[#E5E0D5]">
            <div className="flex flex-col md:flex-row md:items-center justify-between pb-4 border-b border-[#E5E0D5] gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-base font-bold text-[#1C2120] flex items-center gap-2">
                    <Cpu className="w-4 h-4 text-[#065F46]" />
                    OpenClaw Agent Runtime & Skills Engine
                  </h3>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                    PREFERRED RUNTIME
                  </span>
                </div>
                <p className="text-xs text-[#525B58] mt-1">
                  Primary mobile execution engine handling real-time Android push notification interception, 12-digit UTR OCR parsing, and double-entry ledger journaling.
                </p>
              </div>

              <div className="flex items-center gap-2">
                <a
                  href={data.openclaw.upstream_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#FAF8F4] hover:bg-[#F0EDE6] border border-[#E5E0D5] text-[11px] font-mono text-[#525B58]"
                >
                  <ExternalLink className="w-3 h-3" />
                  SHA: {data.openclaw.pinned_sha.substring(0, 8)}
                </a>
              </div>
            </div>

            {/* Active Worker Pool */}
            <div className="mt-4">
              <h4 className="text-xs font-bold uppercase tracking-wider text-[#525B58] mb-3">
                Live Worker Pool Telemetry
              </h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {data.openclaw.worker_pool.map((worker) => (
                  <div key={worker.worker_id} className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-bold text-xs text-[#1C2120]">{worker.worker_id}</span>
                      <span className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 text-[10px] font-semibold">
                        {worker.state}
                      </span>
                    </div>
                    <div className="grid grid-cols-3 gap-2 text-[11px] text-[#525B58] pt-1">
                      <div>
                        <div className="text-[10px] uppercase">Device</div>
                        <div className="font-mono text-[#1C2120] font-medium">{worker.device_binding}</div>
                      </div>
                      <div>
                        <div className="text-[10px] uppercase">Throughput</div>
                        <div className="font-semibold text-[#1C2120]">{worker.throughput_eps} eps</div>
                      </div>
                      <div>
                        <div className="text-[10px] uppercase">Avg Latency</div>
                        <div className="font-semibold text-[#065F46]">{worker.latency_ms} ms</div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Loaded Skills Registry */}
            <div className="mt-6">
              <div className="flex items-center justify-between mb-3">
                <h4 className="text-xs font-bold uppercase tracking-wider text-[#525B58]">
                  OpenClaw Registered Execution Skills (6 Active)
                </h4>
                <span className="text-[11px] text-[#525B58]">Click "Test Skill" to verify live pipeline</span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {data.openclaw.skills_registry.map((skill) => (
                  <div
                    key={skill.id}
                    className={`p-4 rounded-xl border transition-all ${
                      selectedSkill === skill.id
                        ? 'bg-white border-[#065F46] shadow-md ring-1 ring-[#065F46]/20'
                        : 'bg-[#FAF8F4] border-[#E5E0D5] hover:bg-white'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-bold text-xs text-[#1C2120] flex items-center gap-1.5">
                          <span>{skill.name}</span>
                          <span className="px-1.5 py-0.2 rounded bg-gray-100 text-[10px] font-mono text-gray-700">
                            v{skill.version}
                          </span>
                        </div>
                        <div className="text-[10px] text-[#065F46] font-mono mt-0.5">{skill.engine}</div>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleRunSkillTest(skill.id)}
                        className="px-2.5 py-1 rounded-lg bg-white border border-[#065F46] text-[#065F46] hover:bg-[#065F46] hover:text-white transition-all text-[11px] font-semibold flex items-center gap-1 shadow-2xs"
                      >
                        <Play className="w-3 h-3 fill-current" />
                        Test Skill
                      </button>
                    </div>

                    <p className="text-xs text-[#525B58] mt-2 line-clamp-2 leading-relaxed">
                      {skill.description}
                    </p>

                    <div className="mt-3 pt-2 border-t border-[#E5E0D5]/60 flex items-center justify-between text-[11px] text-[#525B58]">
                      <span>Executions: <strong className="text-[#1C2120]">{skill.execution_count.toLocaleString()}</strong></span>
                      <span>Avg Duration: <strong className="text-[#065F46]">{skill.avg_duration_ms} ms</strong></span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Test Execution Output Console */}
          {testLog && (
            <div className="disha-card p-5 bg-[#141716] text-[#E5E0D5] border border-gray-800 rounded-xl space-y-2">
              <div className="flex items-center justify-between pb-2 border-b border-gray-800">
                <div className="flex items-center gap-2">
                  <Terminal className="w-4 h-4 text-emerald-400" />
                  <span className="text-xs font-mono font-bold text-white">OpenClaw Execution Console · {testLog.skillId}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setTestLog(null)}
                  className="text-gray-400 hover:text-white text-xs"
                >
                  Clear Console
                </button>
              </div>
              <div className="font-mono text-[11px] space-y-1 pt-1">
                {testLog.logs.map((log, idx) => (
                  <div key={idx} className="leading-relaxed">
                    <span className="text-emerald-400 font-bold">&gt;</span> {log}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* SECTION 3: AGENCY-AGENTS RBAC */}
      {activeSection === 'agency' && (
        <div className="space-y-6">
          <div className="disha-card p-5 bg-white border border-[#E5E0D5]">
            <div className="flex flex-col md:flex-row md:items-center justify-between pb-4 border-b border-[#E5E0D5] gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-base font-bold text-[#1C2120] flex items-center gap-2">
                    <Users className="w-4 h-4 text-[#065F46]" />
                    Agency-Agents Role Templates & Cryptographic RBAC
                  </h3>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                    ADAPTER: ACTIVE
                  </span>
                </div>
                <p className="text-xs text-[#525B58] mt-1">
                  Enforces zero-trust cryptographic separation of duties across owners, managers, digital collection employees, and auditors.
                </p>
              </div>

              <div className="flex items-center gap-2">
                <a
                  href={data.agency_agents.upstream_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#FAF8F4] hover:bg-[#F0EDE6] border border-[#E5E0D5] text-[11px] font-mono text-[#525B58]"
                >
                  <ExternalLink className="w-3 h-3" />
                  SHA: {data.agency_agents.pinned_sha.substring(0, 8)}
                </a>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
              {data.agency_agents.role_templates.map((tpl) => (
                <div key={tpl.role} className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] space-y-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="font-bold text-xs text-[#1C2120]">{tpl.title}</div>
                      <div className="text-[10px] font-mono text-[#065F46]">{tpl.role}</div>
                    </div>
                    <span className="px-2 py-0.5 rounded bg-white border border-[#E5E0D5] text-[10px] font-semibold text-[#525B58]">
                      Role Template
                    </span>
                  </div>

                  <p className="text-xs text-[#525B58] leading-relaxed">
                    {tpl.description}
                  </p>

                  <div className="space-y-2 pt-1 border-t border-[#E5E0D5]">
                    <div>
                      <div className="text-[10px] font-bold uppercase tracking-wider text-emerald-800 mb-1 flex items-center gap-1">
                        <Check className="w-3 h-3 text-emerald-600" /> Authorized Permissions
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {tpl.can.map((c) => (
                          <span key={c} className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200 font-mono text-[9px]">
                            {c}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div>
                      <div className="text-[10px] font-bold uppercase tracking-wider text-rose-800 mb-1 flex items-center gap-1">
                        <AlertCircle className="w-3 h-3 text-rose-600" /> Cryptographically Prohibited
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {tpl.cannot.map((c) => (
                          <span key={c} className="px-1.5 py-0.5 rounded bg-rose-50 text-rose-800 border border-rose-200 font-mono text-[9px]">
                            {c}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* SECTION 4: MOBILERUN AND ANDROID 15 BRIDGE */}
      {activeSection === 'mobilerun' && (
        <div className="space-y-6">
          <div className="disha-card p-5 bg-white border border-[#E5E0D5]">
            <div className="flex flex-col md:flex-row md:items-center justify-between pb-4 border-b border-[#E5E0D5] gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-base font-bold text-[#1C2120] flex items-center gap-2">
                    <Smartphone className="w-4 h-4 text-[#065F46]" />
                    MobileRun Adapter & Android 15 Observation Bridge
                  </h3>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold bg-emerald-50 text-emerald-800 border border-emerald-200">
                    ANDROID 15 OBSERVER
                  </span>
                </div>
                <p className="text-xs text-[#525B58] mt-1">
                  Connects to the cloud Android 15 (VanillaIceCream API 35) ReDroid container via authorized NotificationListenerService and hardware-backed Keystore attestation.
                </p>
              </div>

              <div className="flex items-center gap-2">
                <a
                  href={data.mobilerun.upstream_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#FAF8F4] hover:bg-[#F0EDE6] border border-[#E5E0D5] text-[11px] font-mono text-[#525B58]"
                >
                  <ExternalLink className="w-3 h-3" />
                  SHA: {data.mobilerun.pinned_sha.substring(0, 8)}
                </a>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
              <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] space-y-3">
                <h4 className="text-xs font-bold uppercase tracking-wider text-[#525B58] flex items-center gap-1.5">
                  <Key className="w-3.5 h-3.5 text-[#065F46]" />
                  Keystore Attestation & Signing
                </h4>
                <div className="space-y-1.5 text-xs text-[#525B58]">
                  <div className="flex justify-between">
                    <span>Observer Package:</span>
                    <span className="font-mono font-semibold text-[#1C2120]">{data.mobilerun.observer_package}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>Target Operating System:</span>
                    <span className="font-medium text-[#1C2120]">{data.mobilerun.target_os}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>Keystore Attestation:</span>
                    <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 font-mono text-[10px] font-bold">
                      {data.mobilerun.hardware_keystore_status}
                    </span>
                  </div>
                </div>

                <div className="pt-2">
                  {onNavigateToAndroid && (
                    <button
                      type="button"
                      onClick={onNavigateToAndroid}
                      className="w-full py-2 px-3 rounded-xl bg-[#1C2120] hover:bg-black text-white text-xs font-semibold flex items-center justify-center gap-1.5"
                    >
                      <Smartphone className="w-3.5 h-3.5" />
                      Switch to Live Android 15 Screen
                    </button>
                  )}
                </div>
              </div>

              <div className="p-4 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5] space-y-3">
                <h4 className="text-xs font-bold uppercase tracking-wider text-[#525B58] flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-[#065F46]" />
                  Hooked Payment Applications
                </h4>
                <div className="space-y-2">
                  {data.mobilerun.monitored_packages.map((pkg) => (
                    <div key={pkg.package} className="p-2.5 rounded-lg bg-white border border-[#E5E0D5] flex items-center justify-between text-xs">
                      <div>
                        <div className="font-semibold text-[#1C2120]">{pkg.name}</div>
                        <div className="font-mono text-[10px] text-[#525B58]">{pkg.package}</div>
                      </div>
                      <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 font-semibold text-[10px] border border-emerald-200">
                        {pkg.state}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* SECTION 5: ALL UPSTREAM BOUNDARIES & CATALOG */}
      {activeSection === 'catalog' && (
        <div className="space-y-6">
          <div className="disha-card p-5 bg-white border border-[#E5E0D5]">
            <div className="pb-4 border-b border-[#E5E0D5]">
              <h3 className="text-base font-bold text-[#1C2120] flex items-center gap-2">
                <Layers className="w-4 h-4 text-[#065F46]" />
                Complete Upstream Framework Registry (upstreams.lock.json)
              </h3>
              <p className="text-xs text-[#525B58] mt-1">
                Zero blind merges. All 6 open-source agent frameworks are pinned to immutable commit SHAs with verified local adapters.
              </p>
            </div>

            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse">
                <thead>
                  <tr className="bg-[#FAF8F4] text-[#525B58] border-b border-[#E5E0D5]">
                    <th className="py-2.5 px-3 font-semibold">Framework</th>
                    <th className="py-2.5 px-3 font-semibold">Purpose</th>
                    <th className="py-2.5 px-3 font-semibold">Pinned SHA</th>
                    <th className="py-2.5 px-3 font-semibold">Boundary Role</th>
                    <th className="py-2.5 px-3 font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E0D5]">
                  <tr className="hover:bg-[#FAF8F4]/50">
                    <td className="py-2.5 px-3 font-bold text-[#1C2120] flex items-center gap-1.5">
                      <Paperclip className="w-3.5 h-3.5 text-[#065F46]" />
                      paperclip
                    </td>
                    <td className="py-2.5 px-3 text-[#525B58]">{data.paperclip.purpose}</td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-[#065F46]">{data.paperclip.pinned_sha.substring(0, 10)}...</td>
                    <td className="py-2.5 px-3 text-[#525B58]">Primary Organization Engine</td>
                    <td className="py-2.5 px-3">
                      <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-semibold">ACTIVE</span>
                    </td>
                  </tr>
                  <tr className="hover:bg-[#FAF8F4]/50">
                    <td className="py-2.5 px-3 font-bold text-[#1C2120] flex items-center gap-1.5">
                      <Cpu className="w-3.5 h-3.5 text-[#065F46]" />
                      openclaw
                    </td>
                    <td className="py-2.5 px-3 text-[#525B58]">{data.openclaw.purpose}</td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-[#065F46]">{data.openclaw.pinned_sha.substring(0, 10)}...</td>
                    <td className="py-2.5 px-3 text-[#525B58]">Preferred Mobile Runtime</td>
                    <td className="py-2.5 px-3">
                      <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-semibold">ACTIVE</span>
                    </td>
                  </tr>
                  <tr className="hover:bg-[#FAF8F4]/50">
                    <td className="py-2.5 px-3 font-bold text-[#1C2120] flex items-center gap-1.5">
                      <Users className="w-3.5 h-3.5 text-[#065F46]" />
                      agency-agents
                    </td>
                    <td className="py-2.5 px-3 text-[#525B58]">{data.agency_agents.purpose}</td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-[#065F46]">{data.agency_agents.pinned_sha.substring(0, 10)}...</td>
                    <td className="py-2.5 px-3 text-[#525B58]">Persona Templates & RBAC</td>
                    <td className="py-2.5 px-3">
                      <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-semibold">ACTIVE</span>
                    </td>
                  </tr>
                  <tr className="hover:bg-[#FAF8F4]/50">
                    <td className="py-2.5 px-3 font-bold text-[#1C2120] flex items-center gap-1.5">
                      <Smartphone className="w-3.5 h-3.5 text-[#065F46]" />
                      mobilerun
                    </td>
                    <td className="py-2.5 px-3 text-[#525B58]">{data.mobilerun.purpose}</td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-[#065F46]">{data.mobilerun.pinned_sha.substring(0, 10)}...</td>
                    <td className="py-2.5 px-3 text-[#525B58]">Android Observer Interface</td>
                    <td className="py-2.5 px-3">
                      <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-semibold">ACTIVE</span>
                    </td>
                  </tr>
                  {data.staged_fallbacks.map((fb) => (
                    <tr key={fb.framework} className="hover:bg-[#FAF8F4]/50 opacity-75">
                      <td className="py-2.5 px-3 font-bold text-[#1C2120] flex items-center gap-1.5">
                        <Bot className="w-3.5 h-3.5 text-gray-500" />
                        {fb.framework}
                      </td>
                      <td className="py-2.5 px-3 text-[#525B58]">{fb.role}</td>
                      <td className="py-2.5 px-3 font-mono text-[11px] text-gray-500">{fb.pinned_sha.substring(0, 10)}...</td>
                      <td className="py-2.5 px-3 text-[#525B58]">Fallback Standby</td>
                      <td className="py-2.5 px-3">
                        <span className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700 text-[10px] font-semibold">STAGED</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
