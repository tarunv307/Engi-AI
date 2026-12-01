"use client";

import React, { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, ThreeEvent, useFrame } from "@react-three/fiber";
import {
  ContactShadows,
  Environment,
  Lightformer,
  OrbitControls,
  useGLTF,
  useProgress,
} from "@react-three/drei";
import * as THREE from "three";
import gsap from "gsap";
import {
  Layers,
  Scissors,
  RotateCcw,
  Box,
  Info,
  AlertTriangle,
} from "lucide-react";

const MODEL_URL = "/models/centrifugal-pump/pump-assembly.glb";

export type ComponentCategory =
  | "casing"
  | "impeller"
  | "shaft"
  | "bearings"
  | "seal"
  | "coupling"
  | "motor"
  | "baseplate";

interface ComponentMeta {
  id: ComponentCategory;
  label: string;
  material: string;
  description: string;
}

const COMPONENT_CATALOG: Record<ComponentCategory, ComponentMeta> = {
  casing: {
    id: "casing",
    label: "Volute Casing & Flanges",
    material: "Cast Steel / Stainless Steel (PBR)",
    description:
      "Spiral volute casing with DN50 axial suction flange, DN32 tangential discharge flange, and bolted suction cover.",
  },
  impeller: {
    id: "impeller",
    label: "Six-Vane Shrouded Impeller",
    material: "Cast Bronze / Alloy",
    description:
      "Closed radial 6-vane impeller keyed to the pump shaft; transfers kinetic energy to the process fluid.",
  },
  shaft: {
    id: "shaft",
    label: "Pump & Motor Drive Shaft",
    material: "Machined Alloy Steel",
    description:
      "Precision-ground horizontal shaft transmitting torque from the electric motor through the coupling to the impeller.",
  },
  bearings: {
    id: "bearings",
    label: "Bearing Housing & Rolling Bearings",
    material: "Cast Housing / Steel Rolling Elements",
    description:
      "Tapered bearing pedestal and dual rolling bearings supporting radial and axial rotor loads.",
  },
  seal: {
    id: "seal",
    label: "Back Cover & Seal Plate",
    material: "Machined Steel / Seal Chamber",
    description:
      "Seated back cover and seal plate enclosing the volute chamber around the rotating pump shaft.",
  },
  coupling: {
    id: "coupling",
    label: "Flexible Coupling & Safety Hood",
    material: "Steel Hubs / Elastomer Spider / Orange Guard",
    description:
      "Pump and motor coupling hubs joined by a flexible spider beneath a removable ventilated safety guard.",
  },
  motor: {
    id: "motor",
    label: "Finned Electric Driver Motor",
    material: "Industrial Blue Finned Frame",
    description:
      "TEFC finned electric motor with cooling fan cowling, terminal box, cable gland, and cast mounting feet.",
  },
  baseplate: {
    id: "baseplate",
    label: "Common Baseplate & Isolation Feet",
    material: "Drilled Structural Base / Rubber Mounts",
    description:
      "Rigid drilled common baseplate with four rubber isolation feet maintaining pump-to-motor alignment.",
  },
};

function classifyNode(nodeName: string): ComponentCategory {
  const n = nodeName.toLowerCase();
  if (n.includes("impeller")) return "impeller";
  if (n.includes("seal")) return "seal";
  if (n.includes("bearing") || n.includes("pedestal") || n.includes("oil fill"))
    return "bearings";
  if (n.includes("shaft")) return "shaft";
  if (n.includes("coupling") || n.includes("hood")) return "coupling";
  if (
    n.includes("motor") ||
    n.includes("terminal") ||
    n.includes("cable") ||
    n.includes("fan") ||
    n.includes("bell")
  )
    return "motor";
  if (n.includes("base") || n.includes("rubber")) return "baseplate";
  return "casing";
}

function explodeOffsetFor(nodeName: string): [number, number, number] {
  const n = nodeName.toLowerCase();
  if (n.includes("suction") || n.includes("dn50") || n.includes("volute face fixing"))
    return [-0.72, 0, 0];
  if (n.includes("volute") || n.includes("dn32") || n.includes("drain"))
    return [-0.38, 0, 0];
  if (n.includes("impeller")) return [-0.08, 0, 0];
  if (n.includes("seal")) return [0.16, 0, 0];
  if (n.includes("bearing") || n.includes("pedestal") || n.includes("oil fill"))
    return [0.36, 0, 0];
  if (n.includes("pump shaft")) return [0.18, 0.22, 0];
  if (n.includes("hood")) return [0.55, 0.45, 0];
  if (n.includes("coupling") || n.includes("spider")) return [0.55, 0, 0];
  if (n.includes("base") || n.includes("rubber")) return [0, -0.22, 0];
  if (
    n.includes("motor") ||
    n.includes("terminal") ||
    n.includes("cable") ||
    n.includes("fan") ||
    n.includes("bell")
  )
    return [0.85, 0, 0];
  return [0, 0, 0];
}

function CADPumpAssembly({
  exploded,
  cutaway,
  selectedCategory,
  onSelectPart,
}: {
  exploded: boolean;
  cutaway: boolean;
  selectedCategory: ComponentCategory | null;
  onSelectPart: (category: ComponentCategory, meshName: string) => void;
}) {
  const { scene } = useGLTF(MODEL_URL);
  const groupRef = useRef<THREE.Group>(null);

  const clipPlane = useMemo(
    () => new THREE.Plane(new THREE.Vector3(0, 0, -1), 0.02),
    []
  );

  // Clone scene once so each mesh can be independently animated & styled
  const parts = useMemo(() => {
    const list: Array<{
      name: string;
      category: ComponentCategory;
      geometry: THREE.BufferGeometry;
      material: THREE.MeshStandardMaterial;
      basePos: THREE.Vector3;
    }> = [];

    scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mesh = obj as THREE.Mesh;
        const origMat = mesh.material as THREE.MeshStandardMaterial;
        const mat = origMat.clone();
        mat.side = THREE.DoubleSide;
        list.push({
          name: mesh.name || "component",
          category: classifyNode(mesh.name || ""),
          geometry: mesh.geometry,
          material: mat,
          basePos: mesh.position.clone(),
        });
      }
    });
    return list;
  }, [scene]);

  const meshRefs = useRef<Record<string, THREE.Mesh | null>>({});

  // GSAP Exploded / Assembled View animation
  useEffect(() => {
    parts.forEach((p) => {
      const m = meshRefs.current[p.name];
      if (!m) return;
      const [ox, oy, oz] = exploded ? explodeOffsetFor(p.name) : [0, 0, 0];
      gsap.to(m.position, {
        x: p.basePos.x + ox,
        y: p.basePos.y + oy,
        z: p.basePos.z + oz,
        duration: 0.85,
        ease: "power3.inOut",
      });
    });
  }, [exploded, parts]);

  // Update Cutaway Clipping Planes & Selection Highlight
  useEffect(() => {
    parts.forEach((p) => {
      const isCasingOrHousing =
        p.category === "casing" || p.category === "motor" || p.category === "coupling";
      p.material.clippingPlanes = cutaway && isCasingOrHousing ? [clipPlane] : [];
      p.material.clipShadows = true;

      if (selectedCategory && p.category === selectedCategory) {
        p.material.emissive.set("#2478D4");
        p.material.emissiveIntensity = 0.35;
      } else {
        p.material.emissive.set("#000000");
        p.material.emissiveIntensity = 0;
      }
      p.material.needsUpdate = true;
    });
  }, [cutaway, selectedCategory, parts, clipPlane]);

  // Subtle idle rotation when nothing is selected
  useFrame((_, delta) => {
    if (groupRef.current && !selectedCategory && !exploded && !cutaway) {
      groupRef.current.rotation.y += delta * 0.12;
    }
  });

  const handlePointerClick = (
    e: ThreeEvent<MouseEvent>,
    category: ComponentCategory,
    name: string
  ) => {
    e.stopPropagation();
    onSelectPart(category, name);
  };

  return (
    <group ref={groupRef} position={[0, -0.55, 0]}>
      {parts.map((p) => (
        <mesh
          key={p.name}
          ref={(el) => {
            meshRefs.current[p.name] = el;
          }}
          geometry={p.geometry}
          material={p.material}
          position={p.basePos}
          castShadow
          receiveShadow
          onClick={(e) => handlePointerClick(e, p.category, p.name)}
        />
      ))}
    </group>
  );
}

function LoadingOverlay() {
  const { progress } = useProgress();
  return (
    <div className="absolute inset-0 z-20 flex flex-col items-center justify-center bg-[#F7F9FC]/90 backdrop-blur-xs">
      <div className="w-56 space-y-2 text-center">
        <p className="text-xs font-semibold text-[#142B49]">
          Loading CAD Assembly... {Math.round(progress)}%
        </p>
        <div className="h-1.5 w-full bg-[#DCE4EE] rounded-full overflow-hidden">
          <div
            className="h-full bg-[#2478D4] transition-all duration-200"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>
    </div>
  );
}

class CanvasErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { hasError: boolean }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="w-full h-full flex flex-col items-center justify-center p-6 text-center bg-[#F7F9FC]">
          <AlertTriangle className="w-8 h-8 text-[#C47B20] mb-2" />
          <p className="text-sm font-semibold text-[#142B49]">
            3D WebGL Viewport Unavailable
          </p>
          <p className="text-xs text-[#4B607F] mt-1 max-w-sm">
            Your browser or device could not initialize WebGL. All EngiAI document
            intelligence, MDS, and TBE workflows remain fully operational.
          </p>
        </div>
      );
    }
    return this.props.children;
  }
}

export function PumpExperience3D() {
  const [exploded, setExploded] = useState(false);
  const [cutaway, setCutaway] = useState(false);
  const [selectedCategory, setSelectedCategory] =
    useState<ComponentCategory | null>(null);
  const [selectedNodeName, setSelectedNodeName] = useState<string | null>(null);

  const selectedMeta = selectedCategory ? COMPONENT_CATALOG[selectedCategory] : null;

  return (
    <div className="space-y-3">
      <div className="relative w-full h-[430px] rounded-xl border border-[#DCE4EE] bg-gradient-to-b from-[#FFFFFF] to-[#F1F5F9] overflow-hidden shadow-sm">
        {/* Top Controls Bar */}
        <div className="absolute top-3 left-3 right-3 z-10 flex flex-wrap items-center justify-between gap-2 pointer-events-none">
          <div className="flex flex-wrap items-center gap-2 pointer-events-auto">
            <button
              type="button"
              onClick={() => {
                setExploded(false);
                setCutaway(false);
              }}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold border transition-colors ${
                !exploded && !cutaway
                  ? "bg-[#142B49] text-white border-[#142B49]"
                  : "bg-white/95 text-[#142B49] border-[#DCE4EE] hover:bg-[#E9F3FF]"
              }`}
            >
              <Box className="w-3.5 h-3.5" /> Assembled
            </button>

            <button
              type="button"
              onClick={() => setExploded((v) => !v)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold border transition-colors ${
                exploded
                  ? "bg-[#2478D4] text-white border-[#2478D4]"
                  : "bg-white/95 text-[#142B49] border-[#DCE4EE] hover:bg-[#E9F3FF]"
              }`}
            >
              <Layers className="w-3.5 h-3.5" /> Exploded View
            </button>

            <button
              type="button"
              onClick={() => setCutaway((v) => !v)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-semibold border transition-colors ${
                cutaway
                  ? "bg-[#C47B20] text-white border-[#C47B20]"
                  : "bg-white/95 text-[#142B49] border-[#DCE4EE] hover:bg-[#E9F3FF]"
              }`}
            >
              <Scissors className="w-3.5 h-3.5" /> Section Cutaway
            </button>
          </div>

          {selectedCategory && (
            <button
              type="button"
              onClick={() => {
                setSelectedCategory(null);
                setSelectedNodeName(null);
              }}
              className="pointer-events-auto inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs font-medium bg-white/95 text-[#4B607F] border border-[#DCE4EE] hover:text-[#142B49]"
            >
              <RotateCcw className="w-3 h-3" /> Reset Selection
            </button>
          )}
        </div>

        <CanvasErrorBoundary>
          <Suspense fallback={<LoadingOverlay />}>
            <Canvas
              shadows
              dpr={[1, 2]}
              gl={{ localClippingEnabled: true, antialias: true }}
              camera={{ position: [2.4, 1.35, 2.8], fov: 38 }}
            >
              <color attach="background" args={["#F7F9FC"]} />
              <ambientLight intensity={0.45} />
              <directionalLight
                position={[4, 6, 4]}
                intensity={1.6}
                castShadow
                shadow-mapSize={[1024, 1024]}
              />
              <directionalLight position={[-4, 3, -3]} intensity={0.6} color="#DCEBFF" />

              {/* Studio PBR Environment Reflections */}
              <Environment resolution={256}>
                <group rotation={[-Math.PI / 3, 0, 0]}>
                  <Lightformer
                    form="rect"
                    intensity={2.2}
                    position={[0, 5, -5]}
                    scale={[10, 4, 1]}
                  />
                  <Lightformer
                    form="rect"
                    intensity={1.4}
                    position={[-5, 2, 2]}
                    rotation-y={Math.PI / 2}
                    scale={[8, 3, 1]}
                  />
                  <Lightformer
                    form="rect"
                    intensity={1.2}
                    position={[5, 2, 2]}
                    rotation-y={-Math.PI / 2}
                    scale={[8, 3, 1]}
                  />
                </group>
              </Environment>

              <CADPumpAssembly
                exploded={exploded}
                cutaway={cutaway}
                selectedCategory={selectedCategory}
                onSelectPart={(cat, nodeName) => {
                  setSelectedCategory(cat);
                  setSelectedNodeName(nodeName);
                }}
              />

              <ContactShadows
                position={[0, -0.55, 0]}
                opacity={0.45}
                scale={6}
                blur={2.2}
                far={3}
              />
              <OrbitControls
                enablePan
                minDistance={1.6}
                maxDistance={6.0}
                maxPolarAngle={Math.PI / 2 + 0.05}
              />
            </Canvas>
          </Suspense>
        </CanvasErrorBoundary>

        {/* Component Inspection Panel */}
        {selectedMeta ? (
          <div className="absolute bottom-3 left-3 right-3 sm:right-auto sm:max-w-md bg-white/95 backdrop-blur-sm border border-[#2478D4] rounded-lg p-3.5 shadow-md">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-xs font-bold text-[#142B49] flex items-center gap-1.5">
                  <Info className="w-3.5 h-3.5 text-[#2478D4]" />
                  {selectedMeta.label}
                </p>
                {selectedNodeName && (
                  <p className="text-[10px] font-mono text-[#4B607F] mt-0.5">
                    CAD Node: {selectedNodeName}
                  </p>
                )}
              </div>
              <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-[#E9F3FF] text-[#2478D4]">
                {selectedMeta.material}
              </span>
            </div>
            <p className="text-xs text-[#4B607F] mt-1.5 leading-relaxed">
              {selectedMeta.description}
            </p>
          </div>
        ) : (
          <div className="pointer-events-none absolute bottom-3 left-3 px-2.5 py-1 rounded bg-white/90 border border-[#DCE4EE] text-[11px] text-[#4B607F]">
            98-Part CAD Assembly • Drag to orbit • Scroll to zoom • Click any component to inspect
          </div>
        )}
      </div>

      {/* Component Selector Strip (Accessible, Zero Root-Unmount Conflict) */}
      <div className="flex flex-wrap items-center gap-1.5">
        {(Object.keys(COMPONENT_CATALOG) as ComponentCategory[]).map((key) => {
          const active = selectedCategory === key;
          return (
            <button
              key={key}
              type="button"
              onClick={() => {
                setSelectedCategory(active ? null : key);
                setSelectedNodeName(null);
              }}
              className={`px-2.5 py-1 rounded-md text-xs font-medium border transition-colors ${
                active
                  ? "bg-[#2478D4] text-white border-[#2478D4]"
                  : "bg-white text-[#4B607F] border-[#DCE4EE] hover:border-[#2478D4] hover:text-[#142B49]"
              }`}
            >
              {COMPONENT_CATALOG[key].label}
            </button>
          );
        })}
      </div>
    </div>
  );
}

useGLTF.preload(MODEL_URL);
