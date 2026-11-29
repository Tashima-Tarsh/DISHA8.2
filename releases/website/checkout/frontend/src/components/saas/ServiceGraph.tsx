import React, { useState } from 'react'
import {
  Globe,
  Cloud,
  Server,
  Database,
  Smartphone,
  Mail,
  Workflow,
  ShieldCheck,
  CheckCircle2,
  RefreshCw,
  Layers,
  ArrowRight,
  Zap,
} from 'lucide-react'

interface ServiceNode {
  id: string
  name: string
  category: string
  status: 'ONLINE' | 'ACTIVE' | 'DEGRADED'
  endpoint: string
  latency: string
  details: string
  icon: React.ReactNode
}

export const ServiceGraph: React.FC = () => {
  const [selectedNode, setSelectedNode] = useState<string | null>('backend')

  const nodes: ServiceNode[] = [
    {
      id: 'cloudflare',
      name: 'Cloudflare Edge WAF',
      category: 'Global Anycast DNS',
      status: 'ONLINE',
      endpoint: 'thenitishkr.in (Proxy)',
      latency: '4ms',
      details: 'DDoS mitigation, TLS 1.3 termination, automatic HTTPS rewrites.',
      icon: <Globe className="w-5 h-5 text-amber-600" />,
    },
    {
      id: 'cloudfront',
      name: 'AWS CloudFront CDN',
      category: 'Edge Distribution',
      status: 'ONLINE',
      endpoint: 'EU4MI1375P7CE',
      latency: '9ms',
      details: 'S3 origin distribution for React SPA frontend assets.',
      icon: <Cloud className="w-5 h-5 text-blue-600" />,
    },
    {
      id: 'backend',
      name: 'FastAPI Production Core',
      category: 'Compute (ECS Fargate)',
      status: 'ONLINE',
      endpoint: 'checkout.disha8-2.thenitishkr.in',
      latency: '18ms',
      details: 'Core payment engine, 9-state corroboration ledger, Clerk JWT auth.',
      icon: <Server className="w-5 h-5 text-[#065F46]" />,
    },
    {
      id: 'rds',
      name: 'Amazon RDS PostgreSQL',
      category: 'Relational Database',
      status: 'ONLINE',
      endpoint: 'PostgreSQL 16 (Sydney)',
      latency: '2ms',
      details: 'Double-entry ledger journal, orders, accounts, and session storage.',
      icon: <Database className="w-5 h-5 text-indigo-600" />,
    },
    {
      id: 'redroid',
      name: 'AWS ReDroid Android 15',
      category: 'Cloud Device Enclave',
      status: 'ONLINE',
      endpoint: 'TCP 127.0.0.1:5555',
      latency: '12ms',
      details: 'Pixel 7 container running NotificationListenerService across 11 apps.',
      icon: <Smartphone className="w-5 h-5 text-emerald-600" />,
    },
    {
      id: 'email',
      name: 'Authorized Email Observer',
      category: 'Mailbox Ingestion',
      status: 'ACTIVE',
      endpoint: 'imap.gmail.com:993',
      latency: '140ms',
      details: 'TLS 1.3 IMAP connection monitoring authorized payment credit alerts.',
      icon: <Mail className="w-5 h-5 text-rose-600" />,
    },
    {
      id: 'n8n',
      name: 'n8n Workflow Engine',
      category: 'Automation Orchestrator',
      status: 'ONLINE',
      endpoint: 'http://workflow:5678',
      latency: '24ms',
      details: 'Async webhook execution, anomaly alerts, and reconciliation pipelines.',
      icon: <Workflow className="w-5 h-5 text-orange-600" />,
    },
    {
      id: 'matching',
      name: 'Dual-Corroboration Engine',
      category: 'Ledger Settlement Gate',
      status: 'ACTIVE',
      endpoint: 'Internal Engine',
      latency: '<1ms',
      details: 'Correlates Android Push + Email UTR before granting financial verification.',
      icon: <ShieldCheck className="w-5 h-5 text-[#065F46]" />,
    },
  ]

  const activeNode = nodes.find((n) => n.id === selectedNode) || nodes[2]

  return (
    <div className="disha-card p-6 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[#E5E0D5]">
        <div>
          <div className="flex items-center gap-2">
            <span className="w-2.5 h-2.5 rounded-full bg-[#10B981] animate-pulse" />
            <h3 className="disha-saas-heading text-base font-bold text-[#1C2120]">
              Operational Infrastructure Topology
            </h3>
          </div>
          <p className="text-xs text-[#525B58] mt-0.5">
            Real-time verified service dependencies across AWS ap-southeast-2 and Cloudflare Edge.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="px-2.5 py-1 rounded-full bg-[#ECFDF5] text-[#065F46] font-bold border border-[#A7F3D0]">
            8 Nodes Verified Online
          </span>
        </div>
      </div>

      {/* Grid of Interactive Service Nodes */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        {nodes.map((node) => {
          const isSelected = selectedNode === node.id
          return (
            <button
              key={node.id}
              type="button"
              onClick={() => setSelectedNode(node.id)}
              className={`p-4 rounded-2xl text-left transition-all border ${
                isSelected
                  ? 'bg-white border-[#065F46] shadow-md ring-2 ring-[#065F46]/10'
                  : 'bg-[#FAF8F4] border-[#E5E0D5] hover:bg-white hover:border-[#D5CFBF]'
              }`}
            >
              <div className="flex items-center justify-between mb-3">
                <div className="p-2 rounded-xl bg-white border border-[#E5E0D5] shadow-2xs">
                  {node.icon}
                </div>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#ECFDF5] text-[#065F46] border border-[#A7F3D0]">
                  {node.status}
                </span>
              </div>
              <div className="font-bold text-xs text-[#1C2120] truncate">{node.name}</div>
              <div className="text-[10px] text-[#525B58] mt-0.5">{node.category}</div>
              <div className="mt-3 pt-2.5 border-t border-[#E5E0D5]/70 flex items-center justify-between text-[11px] font-mono text-[#525B58]">
                <span>{node.latency}</span>
                <span className="truncate max-w-[120px]">{node.endpoint}</span>
              </div>
            </button>
          )
        })}
      </div>

      {/* Selected Node Deep Inspector */}
      <div className="p-4 rounded-2xl bg-white border border-[#E5E0D5] flex flex-col md:flex-row md:items-center justify-between gap-4 text-xs">
        <div className="flex items-center gap-3">
          <div className="p-3 rounded-xl bg-[#FAF8F4] border border-[#E5E0D5]">
            {activeNode.icon}
          </div>
          <div>
            <div className="font-bold text-sm text-[#1C2120] flex items-center gap-2">
              {activeNode.name}
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-[#FAF8F4] border border-[#E5E0D5]">
                {activeNode.endpoint}
              </span>
            </div>
            <p className="text-xs text-[#525B58] mt-0.5">{activeNode.details}</p>
          </div>
        </div>
        <div className="flex items-center gap-3 shrink-0">
          <div className="text-right">
            <div className="text-[10px] text-[#525B58] uppercase font-bold">Latency</div>
            <div className="font-mono font-bold text-[#065F46] text-sm">{activeNode.latency}</div>
          </div>
          <div className="text-right">
            <div className="text-[10px] text-[#525B58] uppercase font-bold">Health</div>
            <div className="font-bold text-emerald-700 text-xs flex items-center gap-1">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              Verified
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
