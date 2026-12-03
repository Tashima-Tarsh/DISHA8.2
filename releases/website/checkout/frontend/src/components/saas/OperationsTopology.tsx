import React, { Suspense, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { Html, OrbitControls } from '@react-three/drei'

export interface TopologyNode {
  id: string
  label: string
  status: string
  tone: 'recorded' | 'attention' | 'unknown'
}
const palette = { recorded: '#4BB69A', attention: '#D9AB65', unknown: '#64748B' }

class SceneBoundary extends React.Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    return this.state.failed ? <div className="h-40 flex items-center justify-center text-sm text-slate-300">3D rendering unavailable. Use the service directory below.</div> : this.props.children
  }
}

export function OperationsTopology({ title = 'Operations topology', nodes, onSelect }: {
  title?: string; nodes: TopologyNode[]; onSelect?: (id: string) => void
}) {
  return <section className="overflow-hidden rounded-2xl border border-[#263B48] bg-[#0B1723] text-[#F2F8F6] shadow-lg">
    <div className="flex flex-wrap justify-between gap-2 px-5 pt-5">
      <div><p className="text-[10px] font-semibold tracking-widest text-[#75D9BD] uppercase">DISHA PRISM</p><h2 className="mt-1 font-semibold text-lg">{title}</h2></div>
      <p className="text-xs text-[#A8BAC6]">Recorded data · No simulated traffic</p>
    </div>
    <div className="h-[340px]" aria-hidden="true">
      <SceneBoundary><Suspense fallback={<div className="p-5 text-xs">Loading topology…</div>}>
        <Canvas orthographic frameloop="demand" camera={{ position: [7, 8, 9], zoom: 48 }} dpr={[1, 1.5]}
          fallback={<div className="p-5 text-sm">3D unavailable. Use the directory below.</div>}>
          <ambientLight intensity={0.85}/><directionalLight position={[4, 8, 4]} intensity={2}/>
          <mesh position={[0,-0.32,0]}><boxGeometry args={[9,0.18,7]}/><meshStandardMaterial color="#162C38" roughness={0.9}/></mesh>
          {nodes.map((n,i) => {
            const x = (i % 3 - 1) * 2.7, z = (Math.floor(i/3) - (Math.ceil(nodes.length/3)-1)/2) * 2.7
            return <group key={n.id} position={[x,0,z]}>
              <mesh position={[0,0,0]}><boxGeometry args={[2.1,0.25,1.8]}/><meshStandardMaterial color="#243D4A"/></mesh>
              <mesh position={[0,0.55,0]} onClick={onSelect ? (event) => { event.stopPropagation(); onSelect(n.id) } : undefined}><boxGeometry args={[1.28,0.85,1.15]}/><meshStandardMaterial color={palette[n.tone]} roughness={0.45} metalness={0.2}/></mesh>
              <Html center position={[0,1.17,0]} style={{pointerEvents:'none',whiteSpace:'nowrap',fontSize:'11px',color:'#E7F3F1',fontWeight:600,textShadow:'0 1px 4px #000'}}>{n.label}</Html>
            </group>
          })}
          <OrbitControls enablePan={false} enableDamping={false} minZoom={25} maxZoom={75} maxPolarAngle={Math.PI/2.2}/>
        </Canvas>
      </Suspense></SceneBoundary>
    </div>
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 p-4 pt-0">
      {nodes.map(n => <button key={n.id} type="button" onClick={() => onSelect?.(n.id)} disabled={!onSelect}
        className="rounded-xl border border-[#314653] bg-[#142633] px-3 py-3 text-left hover:border-[#75D9BD] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#75D9BD] disabled:cursor-default">
        <span className="block text-xs font-semibold">{n.label}</span>
        <span className="mt-1 flex items-center gap-2 text-[11px] text-[#C3D1DA]"><span className="h-2 w-2 rounded-full" style={{backgroundColor:palette[n.tone]}}/>{n.status}</span>
      </button>)}
    </div>
    <p className="px-5 pb-4 text-[11px] text-[#A8BAC6]">Objects represent the displayed records, not measured dependencies or live traffic.</p>
  </section>
}


export function OperationsInventory({ title, nodes, emptyMessage = 'No inventory records available.' }: {
  title: string; nodes: TopologyNode[]; emptyMessage?: string
}) {
  const [page, setPage] = useState(0)
  const pageCount = Math.max(1, Math.ceil(nodes.length / 6))
  const current = Math.min(page, pageCount - 1)
  if (!nodes.length) return <div className="disha-card p-5 text-xs text-[#525B58]">{emptyMessage}</div>
  return <div className="space-y-2">
    <OperationsTopology title={title} nodes={nodes.slice(current * 6, current * 6 + 6)}/>
    {pageCount > 1 && <div className="flex items-center justify-between text-xs">
      <button type="button" disabled={current===0} onClick={()=>setPage(current-1)} className="rounded-lg border px-3 py-2 disabled:opacity-40">Previous</button>
      <span>Page {current+1} of {pageCount} · {nodes.length} records</span>
      <button type="button" disabled={current===pageCount-1} onClick={()=>setPage(current+1)} className="rounded-lg border px-3 py-2 disabled:opacity-40">Next</button>
    </div>}
  </div>
}
