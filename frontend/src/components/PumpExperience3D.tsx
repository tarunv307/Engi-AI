"use client";

import React, { useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Html, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { Layers, Tag, RotateCcw } from "lucide-react";

export type PumpPart = "casing" | "impeller" | "shaft" | "motor" | null;

const PART_DETAILS: Record<
  Exclude<PumpPart, null>,
  { title: string; material: string; role: string }
> = {
  casing: {
    title: "Volute Casing & Nozzles",
    material: "ASTM A216 WCB (Configurable)",
    role: "Converts fluid kinetic energy into discharge pressure; houses suction and discharge flanges.",
  },
  impeller: {
    title: "Closed Radial Impeller",
    material: "Stainless Steel 316 / CF8M",
    role: "Transfers rotational mechanical energy to the process fluid to achieve rated flow and differential head.",
  },
  shaft: {
    title: "Drive Shaft & Mechanical Seal",
    material: "AISI 4140 / Seal Plan 11/52",
    role: "Transmits torque from the driver to the impeller while preventing process fluid leakage.",
  },
  motor: {
    title: "Electric Driver Motor",
    material: "TEFC Squirrel Cage Induction",
    role: "Supplies rated shaft power (kW) at synchronous operating speed (RPM).",
  },
};

function PumpAssembly({
  exploded,
  showLabels,
  selectedPart,
  onSelectPart,
}: {
  exploded: boolean;
  showLabels: boolean;
  selectedPart: PumpPart;
  onSelectPart: (p: PumpPart) => void;
}) {
  const groupRef = useRef<THREE.Group>(null);
  const casingRef = useRef<THREE.Group>(null);
  const impellerRef = useRef<THREE.Group>(null);
  const shaftRef = useRef<THREE.Group>(null);
  const motorRef = useRef<THREE.Group>(null);

  useFrame((_, delta) => {
    if (groupRef.current && !selectedPart) {
      groupRef.current.rotation.y += delta * 0.15;
    }
    if (impellerRef.current) {
      impellerRef.current.rotation.z -= delta * 1.4;
    }
    if (casingRef.current) {
      casingRef.current.position.x = THREE.MathUtils.lerp(
        casingRef.current.position.x,
        exploded ? -1.45 : -0.8,
        0.08
      );
    }
    if (impellerRef.current) {
      impellerRef.current.position.x = THREE.MathUtils.lerp(
        impellerRef.current.position.x,
        exploded ? -0.65 : -0.8,
        0.08
      );
    }
    if (shaftRef.current) {
      shaftRef.current.position.x = THREE.MathUtils.lerp(
        shaftRef.current.position.x,
        exploded ? 0.25 : 0.05,
        0.08
      );
    }
    if (motorRef.current) {
      motorRef.current.position.x = THREE.MathUtils.lerp(
        motorRef.current.position.x,
        exploded ? 1.55 : 1.05,
        0.08
      );
    }
  });

  return (
    <group ref={groupRef} position={[0, -0.1, 0]}>
      {/* Baseplate */}
      <mesh position={[0.1, -1.12, 0]}>
        <boxGeometry args={[4.2, 0.14, 1.5]} />
        <meshStandardMaterial color="#142B49" metalness={0.5} roughness={0.4} />
      </mesh>

      {/* Volute Casing */}
      <group
        ref={casingRef}
        position={[-0.8, 0, 0]}
        onClick={(e) => {
          e.stopPropagation();
          onSelectPart("casing");
        }}
      >
        <mesh rotation={[0, Math.PI / 2, 0]}>
          <torusGeometry args={[0.7, 0.26, 20, 48]} />
          <meshStandardMaterial
            color={selectedPart === "casing" ? "#2478D4" : "#64748B"}
            metalness={0.7}
            roughness={0.28}
            transparent
            opacity={0.78}
          />
        </mesh>
        <mesh position={[0, 0.92, 0]}>
          <cylinderGeometry args={[0.19, 0.22, 0.7, 24]} />
          <meshStandardMaterial
            color={selectedPart === "casing" ? "#2478D4" : "#475569"}
            metalness={0.75}
            roughness={0.25}
          />
        </mesh>
        <mesh position={[-0.5, 0, 0]} rotation={[0, 0, Math.PI / 2]}>
          <cylinderGeometry args={[0.24, 0.26, 0.5, 24]} />
          <meshStandardMaterial
            color={selectedPart === "casing" ? "#2478D4" : "#475569"}
            metalness={0.75}
            roughness={0.25}
          />
        </mesh>
        <Html
          position={[0, 1.45, 0]}
          center
          style={{
            display: showLabels ? "block" : "none",
            pointerEvents: showLabels ? "auto" : "none",
          }}
        >
          <button
            type="button"
            onClick={() => onSelectPart("casing")}
            className="px-2 py-0.5 rounded bg-white/95 border border-[#DCE4EE] text-[11px] font-semibold text-[#142B49] shadow-sm whitespace-nowrap hover:border-[#2478D4]"
          >
            Volute Casing
          </button>
        </Html>
      </group>

      {/* Impeller */}
      <group
        ref={impellerRef}
        position={[-0.8, 0, 0]}
        rotation={[0, Math.PI / 2, 0]}
        onClick={(e) => {
          e.stopPropagation();
          onSelectPart("impeller");
        }}
      >
        <mesh>
          <cylinderGeometry args={[0.2, 0.2, 0.2, 24]} />
          <meshStandardMaterial
            color={selectedPart === "impeller" ? "#21865B" : "#2478D4"}
            metalness={0.85}
            roughness={0.2}
          />
        </mesh>
        {[0, 1, 2, 3, 4, 5].map((idx) => {
          const angle = (idx * Math.PI) / 3;
          return (
            <mesh
              key={idx}
              position={[Math.cos(angle) * 0.32, 0, Math.sin(angle) * 0.32]}
              rotation={[0, -angle + 0.4, 0]}
            >
              <boxGeometry args={[0.34, 0.14, 0.05]} />
              <meshStandardMaterial
                color={selectedPart === "impeller" ? "#21865B" : "#60A5FA"}
                metalness={0.85}
                roughness={0.2}
              />
            </mesh>
          );
        })}
        <Html
          position={[0, -0.78, 0]}
          center
          style={{
            display: showLabels ? "block" : "none",
            pointerEvents: showLabels ? "auto" : "none",
          }}
        >
          <button
            type="button"
            onClick={() => onSelectPart("impeller")}
            className="px-2 py-0.5 rounded bg-white/95 border border-[#DCE4EE] text-[11px] font-semibold text-[#142B49] shadow-sm whitespace-nowrap hover:border-[#2478D4]"
          >
            Impeller
          </button>
        </Html>
      </group>

      {/* Drive Shaft */}
      <group
        ref={shaftRef}
        position={[0.05, 0, 0]}
        onClick={(e) => {
          e.stopPropagation();
          onSelectPart("shaft");
        }}
      >
        <mesh rotation={[0, 0, Math.PI / 2]}>
          <cylinderGeometry args={[0.08, 0.08, 1.5, 20]} />
          <meshStandardMaterial
            color={selectedPart === "shaft" ? "#C47B20" : "#94A3B8"}
            metalness={0.9}
            roughness={0.15}
          />
        </mesh>
        <Html
          position={[0, 0.45, 0]}
          center
          style={{
            display: showLabels ? "block" : "none",
            pointerEvents: showLabels ? "auto" : "none",
          }}
        >
          <button
            type="button"
            onClick={() => onSelectPart("shaft")}
            className="px-2 py-0.5 rounded bg-white/95 border border-[#DCE4EE] text-[11px] font-semibold text-[#142B49] shadow-sm whitespace-nowrap hover:border-[#2478D4]"
          >
            Shaft &amp; Seal
          </button>
        </Html>
      </group>

      {/* Electric Motor */}
      <group
        ref={motorRef}
        position={[1.05, 0, 0]}
        onClick={(e) => {
          e.stopPropagation();
          onSelectPart("motor");
        }}
      >
        <mesh rotation={[0, 0, Math.PI / 2]}>
          <cylinderGeometry args={[0.48, 0.48, 1.15, 28]} />
          <meshStandardMaterial
            color={selectedPart === "motor" ? "#2478D4" : "#1E3A5F"}
            metalness={0.6}
            roughness={0.35}
          />
        </mesh>
        <Html
          position={[0, 0.85, 0]}
          center
          style={{
            display: showLabels ? "block" : "none",
            pointerEvents: showLabels ? "auto" : "none",
          }}
        >
          <button
            type="button"
            onClick={() => onSelectPart("motor")}
            className="px-2 py-0.5 rounded bg-white/95 border border-[#DCE4EE] text-[11px] font-semibold text-[#142B49] shadow-sm whitespace-nowrap hover:border-[#2478D4]"
          >
            Driver Motor
          </button>
        </Html>
      </group>
    </group>
  );
}

export function PumpExperience3D() {
  const [exploded, setExploded] = useState(false);
  const [showLabels, setShowLabels] = useState(true);
  const [selectedPart, setSelectedPart] = useState<PumpPart>(null);

  return (
    <div className="relative w-full h-[380px] rounded-xl border border-[#DCE4EE] bg-white tech-grid-bg overflow-hidden shadow-sm">
      {/* Controls Bar */}
      <div className="absolute top-3 left-3 right-3 z-10 flex items-center justify-between gap-2 pointer-events-none">
        <div className="flex items-center gap-2 pointer-events-auto">
          <button
            type="button"
            onClick={() => setExploded((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold border transition-colors ${
              exploded
                ? "bg-[#2478D4] text-white border-[#2478D4]"
                : "bg-white/95 text-[#142B49] border-[#DCE4EE] hover:bg-[#E9F3FF]"
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            {exploded ? "Exploded View" : "Assembled View"}
          </button>

          <button
            type="button"
            onClick={() => setShowLabels((v) => !v)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold bg-white/95 text-[#142B49] border border-[#DCE4EE] hover:bg-[#E9F3FF]"
          >
            <Tag className="w-3.5 h-3.5" />
            {showLabels ? "Hide Labels" : "Show Labels"}
          </button>
        </div>

        {selectedPart && (
          <button
            type="button"
            onClick={() => setSelectedPart(null)}
            className="pointer-events-auto inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs font-medium bg-white/95 text-[#4B607F] border border-[#DCE4EE] hover:text-[#142B49]"
          >
            <RotateCcw className="w-3 h-3" /> Reset Selection
          </button>
        )}
      </div>

      <Canvas camera={{ position: [2.9, 1.5, 4.1], fov: 40 }} dpr={[1, 2]}>
        <ambientLight intensity={0.85} />
        <directionalLight position={[5, 6, 5]} intensity={1.3} color="#FFFFFF" />
        <directionalLight position={[-4, 2, -4]} intensity={0.6} color="#2478D4" />
        <gridHelper args={[14, 28, "#CBD5E1", "#E2E8F0"]} position={[0, -1.2, 0]} />
        <PumpAssembly
          exploded={exploded}
          showLabels={showLabels}
          selectedPart={selectedPart}
          onSelectPart={setSelectedPart}
        />
        <OrbitControls enablePan={false} minDistance={2.6} maxDistance={6.5} />
      </Canvas>

      {/* Component Information Panel */}
      {selectedPart ? (
        <div className="absolute bottom-3 left-3 right-3 sm:right-auto sm:max-w-sm bg-white/95 backdrop-blur-sm border border-[#2478D4] rounded-lg p-3 shadow-md">
          <p className="text-xs font-bold text-[#142B49]">
            {PART_DETAILS[selectedPart].title}
          </p>
          <p className="text-[11px] font-medium text-[#2478D4] mt-0.5">
            {PART_DETAILS[selectedPart].material}
          </p>
          <p className="text-xs text-[#4B607F] mt-1">
            {PART_DETAILS[selectedPart].role}
          </p>
        </div>
      ) : (
        <div className="pointer-events-none absolute bottom-3 left-3 px-2.5 py-1 rounded bg-white/90 border border-[#DCE4EE] text-[11px] text-[#4B607F]">
          Drag to orbit • Scroll to zoom • Click any pump component to inspect
        </div>
      )}
    </div>
  );
}
