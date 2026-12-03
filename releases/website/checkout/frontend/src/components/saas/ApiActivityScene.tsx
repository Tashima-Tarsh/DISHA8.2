import React, { Suspense, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { Html, OrbitControls } from '@react-three/drei'
import { CubicBezierCurve3, Vector3, type Mesh } from 'three'

export interface ApiActivitySnapshot {
  scope: 'single_api_process'
  window_seconds: number
  sampled_at: number
  groups: {category:string;requests:number;recent_requests:number;client_errors:number;server_errors:number;mean_response_ms:number}[]
}
type Node = {name:string;routes:number;requests:number;recent:number;errors:number;mean:number|null}
const colorFor=(n:Node)=>n.errors?'#F6A575':n.recent?'#61F4CF':'#7894AB'
class Boundary extends React.Component<{children:React.ReactNode},{failed:boolean}> {
  state={failed:false}
  static getDerivedStateFromError(){return {failed:true}}
  render(){return this.state.failed?<p className="p-6 text-sm text-slate-300">WebGL unavailable. See measured records below.</p>:this.props.children}
}
function Pulse({curve,recent,color}:{curve:CubicBezierCurve3;recent:number;color:string}){
  const ref=useRef<Mesh>(null)
  useFrame(({clock})=>{
    if(ref.current&&recent>0) ref.current.position.copy(curve.getPoint((clock.elapsedTime*Math.min(0.8,0.18+Math.log1p(recent)*0.1))%1))
  })
  return recent>0?<mesh ref={ref}><sphereGeometry args={[.085,12,12]}/><meshStandardMaterial color={color} emissive={color} emissiveIntensity={1.5}/></mesh>:null
}
function Branch({node,position,select}:{node:Node;position:Vector3;select:()=>void}){
  const color=colorFor(node)
  const curve=useMemo(()=>new CubicBezierCurve3(new Vector3(),new Vector3(position.x*.26,position.y+.8,position.z*.26),new Vector3(position.x*.7,position.y-.35,position.z*.7),position),[position.x,position.y,position.z])
  return <group>
    <mesh><tubeGeometry args={[curve,40,.021,6,false]}/><meshBasicMaterial color={color} transparent opacity={node.recent?.8:.32}/></mesh>
    <Pulse curve={curve} recent={node.recent} color={color}/>
    <group position={position} onClick={e=>{e.stopPropagation();select()}}>
      <mesh><sphereGeometry args={[.32+Math.min(.25,Math.log1p(node.requests)*.05),28,20]}/><meshStandardMaterial color={color} emissive={color} emissiveIntensity={node.recent?.25:.04} roughness={.23} metalness={.35}/></mesh>
      <Html center position={[0,.8,0]} style={{pointerEvents:'none',whiteSpace:'nowrap',fontSize:11,color:'#E3F2F3',textShadow:'0 1px 4px #000'}}>{node.name}</Html>
    </group>
  </group>
}
export function ApiActivityScene({snapshot,categories}:{snapshot?:ApiActivitySnapshot|null;categories:Record<string,number>}){
  const [selected,setSelected]=useState('')
  const nodes:Node[]=Object.entries(categories).map(([name,routes])=>{
    const m=snapshot?.groups.find(g=>g.category===name)
    return {name,routes,requests:m?.requests??0,recent:m?.recent_requests??0,errors:(m?.client_errors??0)+(m?.server_errors??0),mean:m?.mean_response_ms??null}
  })
  const active=nodes.find(n=>n.name===selected)
  return <section className="overflow-hidden rounded-2xl bg-[#07121E] border border-[#263B48] text-[#F2F8F6]">
    <div className="px-5 pt-5"><p className="text-[10px] tracking-widest text-[#75D9BD] uppercase">DISHA PRISM · API network</p><h2 className="text-lg font-semibold mt-1">API activity galaxy</h2>
    <p className="text-xs text-[#A8BAC6] mt-1">{snapshot?'Measured activity from one API process · rolling approximately 60 seconds':'Activity telemetry unavailable'}</p></div>
    <div className="h-[460px]">
      <Boundary><Suspense fallback={<p className="p-4">Loading 3D network…</p>}>
        <Canvas camera={{position:[8,6,9],fov:48}} dpr={[1,1.5]} fallback={<p>WebGL unavailable</p>}>
          <ambientLight intensity={1.1}/><directionalLight position={[4,7,4]} intensity={2}/>
          <mesh><sphereGeometry args={[.65,32,24]}/><meshStandardMaterial color="#70E0C0" emissive="#207D67" emissiveIntensity={.5} metalness={.4}/></mesh>
          <Html center position={[0,1,0]} style={{pointerEvents:'none',color:'#DEF8EF',whiteSpace:'nowrap',fontSize:13}}>API gateway</Html>
          {nodes.map((node,i)=>{
            const phi=Math.acos(1-2*(i+.5)/Math.max(1,nodes.length)),theta=i*Math.PI*(3-Math.sqrt(5))
            return <Branch key={node.name} node={node} position={new Vector3(3.7*Math.sin(phi)*Math.cos(theta),3.1*Math.cos(phi),3.7*Math.sin(phi)*Math.sin(theta))} select={()=>setSelected(node.name)}/>
          })}
          <OrbitControls enablePan={false} minDistance={5} maxDistance={20}/>
        </Canvas>
      </Suspense></Boundary>
    </div>
    <div className="px-5 pb-5 space-y-3">
      <p className="text-[11px] text-[#A8BAC6]">Moving particles indicate recent aggregate HTTP requests, not individual payments or measured inter-service links. Idle nodes do not animate.</p>
      <label className="block text-xs">Inspect category <select className="block w-full mt-1 rounded-lg bg-[#142633] p-2" value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Select category</option>{nodes.map(n=><option key={n.name}>{n.name}</option>)}</select></label>
      {active&&<div className="text-xs text-[#D4E6E6]">{active.routes} registered routes · {snapshot?active.requests+' observed requests · '+active.errors+' HTTP errors':'Activity unavailable'} · Mean response: {active.mean===null?'Not measured':active.mean+' ms'}</div>}
      <p className="text-[11px] text-[#A8BAC6]">Not distributed tracing. Snapshot: {snapshot?new Date(snapshot.sampled_at*1000).toLocaleTimeString():'Unavailable'}</p>
    </div>
  </section>
}
