import React, { useMemo, useRef, useState, useEffect } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import himalayaCheckoutBg from '../../assets/agentic-checkout-himalaya.jpg'

interface HimalayanSceneProps {
  celebrating?: boolean
}

function hasWebGLSupport(): boolean {
  try {
    const canvas = document.createElement('canvas')
    return !!(window.WebGLRenderingContext && (canvas.getContext('webgl') || canvas.getContext('experimental-webgl')))
  } catch {
    return false
  }
}

function MountainLayer({
  z,
  yOffset,
  color,
  seed,
  scaleX,
  height,
}: {
  z: number
  yOffset: number
  color: string
  seed: number
  scaleX: number
  height: number
}) {
  const geometry = useMemo(() => {
    const segs = 48
    const geom = new THREE.PlaneGeometry(scaleX, height, segs, 1)
    const pos = geom.attributes.position
    for (let i = 0; i <= segs; i++) {
      const x = pos.getX(i)
      const ridge =
        Math.sin(x * 0.45 + seed) * 0.85 +
        Math.cos(x * 0.95 + seed * 1.7) * 0.45 +
        Math.sin(x * 2.1 + seed * 0.5) * 0.18
      pos.setY(i, Math.max(-0.4, ridge) + height * 0.35)
    }
    geom.computeVertexNormals()
    return geom
  }, [seed, scaleX, height])

  return (
    <mesh geometry={geometry} position={[0, yOffset, z]}>
      <meshStandardMaterial color={color} roughness={0.92} metalness={0.05} />
    </mesh>
  )
}

function DriftingClouds() {
  const groupRef = useRef<THREE.Group>(null)
  const clouds = useMemo(
    () => [
      { pos: [-4.5, 1.3, -4.5] as [number, number, number], scale: [3.4, 0.55, 1] as [number, number, number] },
      { pos: [2.8, 1.8, -5.5] as [number, number, number], scale: [4.2, 0.65, 1] as [number, number, number] },
      { pos: [0.2, 0.9, -3.5] as [number, number, number], scale: [3.8, 0.48, 1] as [number, number, number] },
    ],
    []
  )

  useFrame((state) => {
    if (!groupRef.current) return
    const t = state.clock.getElapsedTime()
    groupRef.current.children.forEach((child, idx) => {
      child.position.x = ((clouds[idx].pos[0] + t * (0.08 + idx * 0.03) + 8) % 16) - 8
    })
  })

  return (
    <group ref={groupRef}>
      {clouds.map((c, idx) => (
        <mesh key={idx} position={c.pos} scale={c.scale}>
          <sphereGeometry args={[0.8, 16, 12]} />
          <meshBasicMaterial color="#FAF8F4" transparent opacity={0.18} depthWrite={false} />
        </mesh>
      ))}
    </group>
  )
}

function SnowfallParticles() {
  const ref = useRef<THREE.Points>(null)
  const count = 160
  const positions = useMemo(() => {
    const arr = new Float32Array(count * 3)
    for (let i = 0; i < count; i++) {
      arr[i * 3] = (Math.random() - 0.5) * 18
      arr[i * 3 + 1] = Math.random() * 9 - 2
      arr[i * 3 + 2] = -1 - Math.random() * 6
    }
    return arr
  }, [])

  useFrame((_, delta) => {
    if (!ref.current) return
    const pos = ref.current.geometry.attributes.position as THREE.BufferAttribute
    for (let i = 0; i < count; i++) {
      let y = pos.getY(i) - delta * 0.32
      if (y < -2.5) y = 6.5
      pos.setY(i, y)
    }
    pos.needsUpdate = true
  })

  return (
    <points ref={ref}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
      </bufferGeometry>
      <pointsMaterial color="#FFFFFF" size={0.045} transparent opacity={0.55} sizeAttenuation />
    </points>
  )
}

function CelebrationPetalsAndGold() {
  const groupRef = useRef<THREE.Group>(null)
  const items = useMemo(
    () =>
      Array.from({ length: 36 }, (_, i) => ({
        x: (Math.random() - 0.5) * 7.5,
        y: Math.random() * 5 - 1,
        z: (Math.random() - 0.5) * 2.5 + 0.5,
        speed: 0.35 + Math.random() * 0.45,
        rotSpeed: (Math.random() - 0.5) * 2.2,
        isGold: i % 3 === 0,
      })),
    []
  )

  useFrame((state, delta) => {
    if (!groupRef.current) return
    const t = state.clock.getElapsedTime()
    groupRef.current.children.forEach((child, idx) => {
      const it = items[idx]
      child.position.y -= delta * it.speed
      child.position.x += Math.sin(t * 1.4 + idx) * delta * 0.25
      child.rotation.z += delta * it.rotSpeed
      child.rotation.x += delta * it.rotSpeed * 0.6
      if (child.position.y < -3) {
        child.position.y = 3.5
      }
    })
  })

  return (
    <group ref={groupRef}>
      {items.map((it, idx) => (
        <mesh key={idx} position={[it.x, it.y, it.z]}>
          {it.isGold ? <octahedronGeometry args={[0.045, 0]} /> : <planeGeometry args={[0.09, 0.055]} />}
          <meshStandardMaterial
            color={it.isGold ? '#D4AF37' : idx % 2 === 0 ? '#FAF8F4' : '#A7F3D0'}
            emissive={it.isGold ? '#D4AF37' : '#065F46'}
            emissiveIntensity={it.isGold ? 0.5 : 0.15}
            side={THREE.DoubleSide}
            transparent
            opacity={0.85}
          />
        </mesh>
      ))}
    </group>
  )
}

function ParallaxRig() {
  const target = useRef({ x: 0, y: 0 })
  useEffect(() => {
    const onMove = (e: PointerEvent) => {
      target.current.x = ((e.clientX / window.innerWidth) - 0.5) * 0.45
      target.current.y = ((e.clientY / window.innerHeight) - 0.5) * -0.22
    }
    window.addEventListener('pointermove', onMove, { passive: true })
    return () => window.removeEventListener('pointermove', onMove)
  }, [])

  useFrame((state) => {
    state.camera.position.x += (target.current.x - state.camera.position.x) * 0.04
    state.camera.position.y += (target.current.y - state.camera.position.y) * 0.04
    state.camera.lookAt(0, 0, -2)
  })
  return null
}

export const HimalayanScene: React.FC<HimalayanSceneProps> = ({ celebrating = false }) => {
  const [useStaticFallback, setUseStaticFallback] = useState(false)

  useEffect(() => {
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches
    if (reduced || !hasWebGLSupport()) {
      setUseStaticFallback(true)
    }
  }, [])

  if (useStaticFallback) {
    return (
      <div
        className="fixed inset-0 bg-cover bg-center pointer-events-none"
        style={{ backgroundImage: `url(${himalayaCheckoutBg})` }}
        aria-hidden="true"
      >
        <div className="absolute inset-0 bg-gradient-to-b from-[#FAF8F4]/15 via-transparent to-[#0D1110]/45" />
      </div>
    )
  }

  return (
    <div className="fixed inset-0 pointer-events-none overflow-hidden" aria-hidden="true">
      {/* Realistic Himalayan sunrise photograph with subtle atmospheric depth */}
      <div
        className="absolute -inset-3 bg-cover bg-center scale-[1.03]"
        style={{ backgroundImage: `url(${himalayaCheckoutBg})` }}
      />
      <div className="absolute inset-0 bg-gradient-to-b from-[#FAF8F4]/10 via-transparent to-[#0D1110]/40" />
      <Canvas
        dpr={[1, 1.5]}
        camera={{ position: [0, 0, 4.5], fov: 45 }}
        gl={{ antialias: true, alpha: true, powerPreference: 'low-power' }}
      >
        <ambientLight intensity={0.85} color="#FAF8F4" />
        <directionalLight position={[5, 4, 3]} intensity={1.25} color="#FDE68A" />
        <ParallaxRig />
        <DriftingClouds />
        <SnowfallParticles />
        {celebrating && <CelebrationPetalsAndGold />}
      </Canvas>
    </div>
  )
}
