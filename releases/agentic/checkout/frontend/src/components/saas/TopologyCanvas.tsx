import React, { useRef } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { Html, Line, OrbitControls } from '@react-three/drei'
import * as THREE from 'three'

export interface TopologyNode {
  id: string
  label: string
  status: 'online' | 'degraded' | 'unavailable'
  position: [number, number, number]
}

interface TopologyCanvasProps {
  nodes: TopologyNode[]
  edges: [string, string][]
}

const STATUS_COLOR: Record<TopologyNode['status'], string> = {
  online: '#065F46',
  degraded: '#B45309',
  unavailable: '#9CA3AF',
}

function NodeMesh({ node }: { node: TopologyNode }) {
  const meshRef = useRef<THREE.Mesh>(null)
  useFrame((_, delta) => {
    if (meshRef.current) {
      meshRef.current.rotation.y += delta * 0.35
    }
  })

  return (
    <group position={node.position}>
      <mesh ref={meshRef}>
        <octahedronGeometry args={[0.32, 0]} />
        <meshStandardMaterial
          color={STATUS_COLOR[node.status]}
          roughness={0.35}
          metalness={0.2}
        />
      </mesh>
      <Html distanceFactor={8} position={[0, -0.55, 0]} center>
        <div className="px-2 py-0.5 rounded-md bg-white/95 border border-[#E5E0D5] shadow-sm text-[10px] font-semibold text-[#1C2120] whitespace-nowrap">
          {node.label}
        </div>
      </Html>
    </group>
  )
}

export const TopologyCanvas: React.FC<TopologyCanvasProps> = ({ nodes, edges }) => {
  const nodeMap = new Map(nodes.map((n) => [n.id, n]))

  return (
    <div className="w-full h-64 rounded-xl overflow-hidden border border-[#E5E0D5] bg-[#FAF8F4]">
      <Canvas camera={{ position: [0, 1.5, 6.2], fov: 42 }}>
        <ambientLight intensity={0.85} />
        <directionalLight position={[4, 6, 4]} intensity={0.9} />
        {edges.map(([fromId, toId], idx) => {
          const a = nodeMap.get(fromId)
          const b = nodeMap.get(toId)
          if (!a || !b) return null
          return (
            <Line
              key={idx}
              points={[a.position, b.position]}
              color="#D2CBC0"
              lineWidth={1.5}
            />
          )
        })}
        {nodes.map((node) => (
          <NodeMesh key={node.id} node={node} />
        ))}
        <OrbitControls enableZoom={false} enablePan={false} autoRotate autoRotateSpeed={0.6} />
      </Canvas>
    </div>
  )
}
