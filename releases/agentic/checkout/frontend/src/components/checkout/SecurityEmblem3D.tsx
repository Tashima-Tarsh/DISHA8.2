import React, { useRef } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { Check, ShieldCheck } from 'lucide-react'

function EmblemMesh({ verified }: { verified: boolean }) {
  const ref = useRef<THREE.Mesh>(null)
  useFrame((_, delta) => {
    if (ref.current) {
      ref.current.rotation.y += delta * (verified ? 0.4 : 1.1)
      ref.current.rotation.x = Math.sin(Date.now() * 0.001) * 0.15
    }
  })

  return (
    <mesh ref={ref}>
      <octahedronGeometry args={[0.85, 0]} />
      <meshStandardMaterial
        color={verified ? '#10B981' : '#065F46'}
        emissive={verified ? '#065F46' : '#022C22'}
        emissiveIntensity={0.35}
        roughness={0.22}
        metalness={0.65}
      />
    </mesh>
  )
}

export const SecurityEmblem3D: React.FC<{ verified: boolean }> = ({ verified }) => {
  return (
    <div className="relative w-24 h-24 mx-auto flex items-center justify-center">
      <div className="absolute inset-0">
        <Canvas camera={{ position: [0, 0, 2.8], fov: 42 }} gl={{ alpha: true, antialias: true }}>
          <ambientLight intensity={0.9} />
          <directionalLight position={[2, 3, 4]} intensity={1.2} color="#FDE68A" />
          <EmblemMesh verified={verified} />
        </Canvas>
      </div>
      <div className="relative z-10 w-10 h-10 rounded-full bg-white/90 backdrop-blur-sm shadow-md flex items-center justify-center">
        {verified ? (
          <Check className="w-5 h-5 text-[#065F46] stroke-[3]" />
        ) : (
          <ShieldCheck className="w-5 h-5 text-[#065F46]" />
        )}
      </div>
    </div>
  )
}
