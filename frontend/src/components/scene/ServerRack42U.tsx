import { useMemo, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import { Html } from "@react-three/drei";
import * as THREE from "three";
import { RACK_COORDS, RACK_D, RACK_FEET_H, RACK_H, RACK_W } from "./constants";
import {
  getHexMeshTextures,
  getServerFaceplateTexture,
  getSteelRoughnessTexture,
  getSwitchFaceplateTexture,
} from "./textures";
import type { RackInfo, ViewMode } from "../../types/protocol";

interface Props {
  rack: RackInfo;
  viewMode: ViewMode;
  stageLocked?: boolean;
  lateralMode?: { active: boolean; isolated: boolean; phase?: number };
  isFocused: boolean;
  isFirstPerson: boolean;
  badgeText: string;
  onSelect: () => void;
}

const SERVER_Y_SLOTS = [1.80, 1.59, 1.38, 1.17, 0.96, 0.75, 0.54, 0.33];

function PatchCableBundle({
  points,
  color,
}: {
  points: [number, number, number][];
  color: string;
}) {
  const geometry = useMemo(() => {
    const curve = new THREE.CatmullRomCurve3(
      points.map((p) => new THREE.Vector3(p[0], p[1], p[2]))
    );
    return new THREE.TubeGeometry(curve, 16, 0.009, 6, false);
  }, [points]);

  return (
    <mesh geometry={geometry}>
      <meshStandardMaterial color={color} roughness={0.45} metalness={0.1} />
    </mesh>
  );
}

export function ServerRack42U({
  rack,
  viewMode,
  stageLocked = false,
  lateralMode,
  isFocused,
  isFirstPerson,
  badgeText,
  onSelect,
}: Props) {
  const pos = RACK_COORDS[rack.id] || [0, 0, 0];
  const { camera } = useThree();
  const doorPivotRef = useRef<THREE.Group>(null);
  const labelRef = useRef<HTMLDivElement>(null);

  const hexTex = useMemo(() => getHexMeshTextures(), []);
  const steelRough = useMemo(() => getSteelRoughnessTexture(), []);

  const switchRole: "leaf" | "spine" | "border" =
    rack.id === "Rack-B1" || rack.id === "Rack-B2"
      ? "spine"
      : rack.id === "Rack-B4"
        ? "border"
        : "leaf";

  const switchTex = useMemo(() => getSwitchFaceplateTexture(switchRole), [switchRole]);
  const computeTex = useMemo(() => getServerFaceplateTexture("compute"), []);
  const scrubberTex = useMemo(() => getServerFaceplateTexture("scrubber"), []);
  const alertTex = useMemo(() => getServerFaceplateTexture("target_alert"), []);
  const isolatedTex = useMemo(() => getServerFaceplateTexture("target_isolated"), []);

  const isXray = viewMode === "xray";
  const isThermal = viewMode === "thermal";

  const accentColor =
    rack.status === "attack"
      ? "#ef4444"
      : rack.status === "isolated"
        ? "#f59e0b"
        : rack.status === "warning"
          ? "#a855f7"
          : rack.status === "down"
            ? "#64748b"
            : "#22c55e";

  const thermalHex =
    rack.temp_out_c >= 33.8
      ? "#ef4444"
      : rack.temp_out_c >= 32.8
        ? "#f59e0b"
        : "#0ea5e9";

  // Smoothly swing perforated front mesh door open when focused or approached in First-Person
  useFrame((_, delta) => {
    const frontSign = pos[2] > 0 ? -1 : 1;
    const distToRack = Math.hypot(
      camera.position.x - pos[0],
      camera.position.z - (pos[2] + frontSign * (RACK_D / 2))
    );
    const shouldOpenDoor =
      !isThermal &&
      !isXray &&
      (isFocused || (isFirstPerson && distToRack < 2.25));

    if (doorPivotRef.current) {
      const targetAngle = shouldOpenDoor ? -1.78 : 0;
      doorPivotRef.current.rotation.y = THREE.MathUtils.lerp(
        doorPivotRef.current.rotation.y,
        targetAngle,
        Math.min(1, delta * 5.2)
      );
    }

    if (labelRef.current) {
      const hideCloseFp = isFirstPerson && distToRack < 1.65;
      labelRef.current.style.opacity = hideCloseFp ? "0" : "1";
    }
  });

  const bodyColor = isThermal ? "#dbe2eb" : "#1f252d";
  const bodyRough = isThermal ? 0.8 : 0.56;
  const bodyMetal = isThermal ? 0.05 : 0.42;

  const effectiveBadge = isThermal
    ? `${rack.temp_out_c.toFixed(1)}°C · ${rack.power_kw.toFixed(2)}kW`
    : badgeText;

  return (
    <group
      position={[pos[0], RACK_FEET_H, pos[2]]}
      userData={{ rackId: rack.id }}
      onClick={(e) => {
        e.stopPropagation();
        if (document.pointerLockElement) return;
        if (e.delta > 4) return;
        onSelect();
      }}
    >
      {/* Rotatable physical rack body (Row A faces -Z into central Cold Aisle; Row B faces +Z) */}
      <group rotation={[0, rack.row === "A" ? Math.PI : 0, 0]}>
      {stageLocked && isFocused && !lateralMode?.active && (
        <group position={[0, rack.id === "Rack-B1" || rack.id === "Rack-B2" ? 2.04 : SERVER_Y_SLOTS[4], RACK_D / 2 + .01]}>
          <mesh>
            <boxGeometry args={[.86, .185, .008]}/>
            <meshBasicMaterial color="#ffb020" transparent opacity={.22} depthWrite={false}/>
          </mesh>
          <Html position={rack.id === "Rack-B2" ? [0, .25, .015] : [.55, 0, .015]}
            center={rack.id === "Rack-B2"} zIndexRange={[7,5]} style={{pointerEvents:"none"}}>
            <div className="gs-target" style={rack.id === "Rack-B2" ? undefined : {transform:"translateY(-50%)"}}>
              {rack.id === "Rack-B2" ? "B2 · 42U · Spine-2" : rack.id === "Rack-B1" ? "B1 · 42U · Spine-1" : "A2 · 18U · host3"}
            </div>
          </Html>
        </group>
      )}
      {lateralMode?.active && rack.id === "Rack-A2" && (
        <>
          <group position={[0, SERVER_Y_SLOTS[4], RACK_D / 2 + 0.01]}>
            <mesh>
              <boxGeometry args={[0.84, 0.175, 0.008]} />
              <meshBasicMaterial color={lateralMode.isolated ? "#f59e0b" : "#ef4444"} transparent opacity={0.24} depthWrite={false} />
            </mesh>
            <Html position={[0, -0.14, 0.02]} center distanceFactor={3.6} zIndexRange={[7, 5]} style={{ pointerEvents: "none" }}>
              <div className={`gs-pin ${lateralMode.isolated ? "gs-pin-amber" : "gs-pin-red"}`}>
                <i />{lateralMode.isolated ? "A2·18U host3 · 3号口已隔离" : "A2·18U host3 · 3号口"}
              </div>
            </Html>
          </group>
          {(lateralMode.phase ?? 3) >= 2 && (
            <group position={[0, SERVER_Y_SLOTS[2], RACK_D / 2 + 0.01]}>
              <mesh>
                <boxGeometry args={[0.84, 0.175, 0.008]} />
                <meshBasicMaterial color="#10b981" transparent opacity={0.2} depthWrite={false} />
              </mesh>
              <Html position={[0, 0.08, 0.02]} center distanceFactor={3.6} zIndexRange={[7, 5]} style={{ pointerEvents: "none" }}>
                <div className="gs-pin gs-pin-green">
                  <i />30U host4 · 4号口保留
                </div>
              </Html>
            </group>
          )}
          {(lateralMode.phase ?? 3) >= 1 && (
            <>
              <mesh position={[-0.22, 2.04, RACK_D / 2 - 0.055]}>
                <boxGeometry args={[0.06, 0.04, 0.025]} />
                <meshBasicMaterial color={lateralMode.isolated ? "#f59e0b" : "#ef4444"} />
              </mesh>
              <mesh position={[0.24, 2.04, RACK_D / 2 - 0.055]}>
                <boxGeometry args={[0.06, 0.04, 0.025]} />
                <meshBasicMaterial color="#10b981" />
              </mesh>
              <Html position={[0, 2.15, RACK_D / 2 + 0.02]} center distanceFactor={3.6} zIndexRange={[8, 5]} style={{ pointerEvents: "none" }}>
                <div className="gs-pin gs-pin-switch">
                  <span style={{ color: lateralMode.isolated ? "#fde68a" : "#fecaca" }}>
                    {lateralMode.isolated ? "3号口(s2-eth3) 阻断" : "3号口(s2-eth3) 源口"}
                  </span>
                  <em>|</em>
                  <span style={{ color: "#a7f3d0" }}>4号口 保留</span>
                </div>
              </Html>
            </>
          )}
        </>
      )}
      {lateralMode?.active && rack.id === "Rack-A3" && (
        <group position={[0, SERVER_Y_SLOTS[4], RACK_D / 2 + 0.01]}>
          <mesh>
            <boxGeometry args={[0.84, 0.175, 0.008]} />
            <meshBasicMaterial color={lateralMode.isolated ? "#10b981" : "#ef4444"} transparent opacity={0.22} depthWrite={false} />
          </mesh>
          <Html position={[0, -0.14, 0.02]} center distanceFactor={3.6} zIndexRange={[7, 5]} style={{ pointerEvents: "none" }}>
            <div className={`gs-pin ${lateralMode.isolated ? "gs-pin-green" : "gs-pin-red"}`}>
              <i />{lateralMode.isolated ? "A3·18U host5 · 已阻断安全" : "A3·18U host5 · 5号口"}
            </div>
          </Html>
        </group>
      )}
      {/* 4 Adjustable Leveling Feet (sitting on y = 0 raised floor) */}
      {[
        [-RACK_W / 2 + 0.08, -RACK_D / 2 + 0.08],
        [RACK_W / 2 - 0.08, -RACK_D / 2 + 0.08],
        [-RACK_W / 2 + 0.08, RACK_D / 2 - 0.08],
        [RACK_W / 2 - 0.08, RACK_D / 2 - 0.08],
      ].map(([fx, fz], i) => (
        <mesh key={i} position={[fx, -RACK_FEET_H / 2, fz]}>
          <cylinderGeometry args={[0.032, 0.038, RACK_FEET_H, 10]} />
          <meshStandardMaterial color="#475569" metalness={0.7} roughness={0.35} />
        </mesh>
      ))}

      {/* Outer Cabinet Structural Shell (Left, Right, Rear, Top, Bottom) */}
      {isXray ? (
        <mesh position={[0, RACK_H / 2, 0]}>
          <boxGeometry args={[RACK_W, RACK_H, RACK_D]} />
          <meshPhysicalMaterial
            color="#38bdf8"
            transparent
            opacity={0.11}
            roughness={0.18}
            depthWrite={false}
          />
        </mesh>
      ) : (
        <group>
          {/* Left side panel */}
          <mesh position={[-RACK_W / 2 + 0.02, RACK_H / 2, 0]} castShadow receiveShadow>
            <boxGeometry args={[0.04, RACK_H, RACK_D]} />
            <meshStandardMaterial
              color={bodyColor}
              roughness={bodyRough}
              metalness={bodyMetal}
              roughnessMap={isThermal ? null : steelRough}
            />
          </mesh>
          {/* Right side panel */}
          <mesh position={[RACK_W / 2 - 0.02, RACK_H / 2, 0]} castShadow receiveShadow>
            <boxGeometry args={[0.04, RACK_H, RACK_D]} />
            <meshStandardMaterial
              color={bodyColor}
              roughness={bodyRough}
              metalness={bodyMetal}
              roughnessMap={isThermal ? null : steelRough}
            />
          </mesh>
          {/* Rear double-leaf perforated exhaust door */}
          <mesh position={[0, RACK_H / 2, -RACK_D / 2 + 0.025]} castShadow receiveShadow>
            <boxGeometry args={[RACK_W - 0.08, RACK_H, 0.05]} />
            <meshStandardMaterial
              color={isThermal ? "#cfd7e2" : "#171c22"}
              bumpMap={isThermal ? null : hexTex.bumpMap}
              bumpScale={0.008}
              roughness={bodyRough}
              metalness={bodyMetal}
            />
          </mesh>
          {/* Rear double-door center mullion & exhaust status LED */}
          {!isThermal && (
            <>
              <mesh position={[0, RACK_H / 2, -RACK_D / 2 - 0.003]}>
                <boxGeometry args={[0.036, RACK_H - 0.08, 0.012]} />
                <meshStandardMaterial color="#1f252d" roughness={0.45} metalness={0.55} />
              </mesh>
              <mesh position={[0, RACK_H - 0.022, -RACK_D / 2 - 0.002]}>
                <boxGeometry args={[0.52, 0.016, 0.008]} />
                <meshStandardMaterial
                  color={accentColor}
                  emissive={accentColor}
                  emissiveIntensity={rack.status === "normal" ? 0.5 : 1.2}
                />
              </mesh>
            </>
          )}
          {/* Top roof cap */}
          <mesh position={[0, RACK_H - 0.025, 0]} castShadow receiveShadow>
            <boxGeometry args={[RACK_W, 0.05, RACK_D]} />
            <meshStandardMaterial color={bodyColor} roughness={bodyRough} metalness={bodyMetal} />
          </mesh>
          {/* Bottom base */}
          <mesh position={[0, 0.025, 0]} receiveShadow>
            <boxGeometry args={[RACK_W, 0.05, RACK_D]} />
            <meshStandardMaterial color={bodyColor} roughness={bodyRough} metalness={bodyMetal} />
          </mesh>
          {/* Top-front slim restrained status LED strip */}
          <mesh position={[0, RACK_H - 0.022, RACK_D / 2 + 0.002]}>
            <boxGeometry args={[0.52, 0.016, 0.008]} />
            <meshStandardMaterial
              color={isThermal ? thermalHex : accentColor}
              emissive={isThermal ? thermalHex : accentColor}
              emissiveIntensity={rack.status === "normal" && !isThermal ? 0.55 : 1.25}
            />
          </mesh>
        </group>
      )}

      {/* Thermal Clay Mode: subtle localized rear/top hotspot surface accent */}
      {isThermal && (
        <mesh position={[0, RACK_H * 0.56, -RACK_D / 2 + 0.01]}>
          <boxGeometry args={[RACK_W - 0.04, RACK_H * 0.78, 0.03]} />
          <meshStandardMaterial
            color={thermalHex}
            emissive={thermalHex}
            emissiveIntensity={rack.temp_out_c >= 33.8 ? 0.75 : rack.temp_out_c >= 32.8 ? 0.35 : 0.12}
            transparent
            opacity={rack.temp_out_c >= 33.8 ? 0.85 : 0.45}
            roughness={0.7}
          />
        </mesh>
      )}

      {/* True 3D 19-inch Interior Assembly (Visible behind hex mesh, on door open, and in X-Ray) */}
      {!isThermal && (
        <group>
          {/* Dark interior backing */}
          <mesh position={[0, RACK_H / 2, -0.1]}>
            <boxGeometry args={[RACK_W - 0.1, RACK_H - 0.12, 0.72]} />
            <meshStandardMaterial
              color={isXray ? "#111827" : "#0d1117"}
              transparent={isXray}
              opacity={isXray ? 0.3 : 1}
              roughness={0.8}
            />
          </mesh>

          {/* Left & Right Brushed 19" Vertical Mounting Rails */}
          {[-0.41, 0.41].map((rx, idx) => (
            <mesh key={`rail-${idx}`} position={[rx, RACK_H / 2, RACK_D / 2 - 0.13]}>
              <boxGeometry args={[0.036, RACK_H - 0.14, 0.025]} />
              <meshStandardMaterial color="#9aa5b4" metalness={0.75} roughness={0.32} />
            </mesh>
          ))}

          {/* Top 1U ToR / Spine Switch */}
          <group position={[0, 2.04, RACK_D / 2 - 0.24]}>
            <mesh castShadow>
              <boxGeometry args={[0.78, 0.088, 0.34]} />
              <meshStandardMaterial
                color={
                  isXray && (rack.status === "attack" || rack.status === "warning")
                    ? "#f59e0b"
                    : "#1e2734"
                }
                metalness={0.45}
                roughness={0.45}
              />
            </mesh>
            <mesh position={[0, 0, 0.172]}>
              <planeGeometry args={[0.76, 0.084]} />
              <meshStandardMaterial map={switchTex} roughness={0.42} metalness={0.22} />
            </mesh>
            {/* Combed 3D teal & yellow fiber patch cables */}
            <PatchCableBundle
              color="#14b8a6"
              points={[
                [-0.22, 0.0, 0.18],
                [-0.36, -0.04, 0.23],
                [-0.44, -0.25, 0.2],
                [-0.44, -0.65, 0.16],
              ]}
            />
            <PatchCableBundle
              color="#eab308"
              points={[
                [0.24, 0.0, 0.18],
                [0.37, -0.05, 0.23],
                [0.44, -0.28, 0.2],
                [0.44, -0.72, 0.16],
              ]}
            />
          </group>

          {/* 8x Stacked 2U Enterprise Servers */}
          {SERVER_Y_SLOTS.map((sy, idx) => {
            const isTargetSlot =
              (rack.id === "Rack-A2" && idx === 4) || (rack.id === "Rack-B3" && idx === 3);
            const isAttacked = isTargetSlot && rack.status === "attack";
            const isIsolated = isTargetSlot && rack.status === "isolated";
            const isScrubber = rack.id === "Rack-B3" && idx >= 2 && idx <= 5;

            const faceTex = isAttacked
              ? alertTex
              : isIsolated
                ? isolatedTex
                : isScrubber
                  ? scrubberTex
                  : computeTex;

            return (
              <group key={idx} position={[0, sy, RACK_D / 2 - 0.30]}>
                <mesh castShadow>
                  <boxGeometry args={[0.78, 0.168, 0.46]} />
                  <meshStandardMaterial
                    color={
                      isXray
                        ? isAttacked
                          ? "#ef4444"
                          : isIsolated
                            ? "#f59e0b"
                            : "#22c55e"
                        : "#181e27"
                    }
                    transparent={isXray}
                    opacity={isXray ? 0.78 : 1}
                    metalness={0.4}
                    roughness={0.5}
                  />
                </mesh>
                {!isXray && (
                  <mesh position={[0, 0, 0.232]}>
                    <planeGeometry args={[0.76, 0.156]} />
                    <meshStandardMaterial map={faceTex} roughness={0.44} metalness={0.25} />
                  </mesh>
                )}
                {/* Brushed aluminum left & right rack-ear latch handles */}
                {[-0.37, 0.37].map((lx, li) => (
                  <mesh key={li} position={[lx, 0, 0.245]}>
                    <boxGeometry args={[0.022, 0.13, 0.02]} />
                    <meshStandardMaterial color="#cbd5e1" metalness={0.82} roughness={0.25} />
                  </mesh>
                ))}

                {/* Restrained Target Host Alert Perimeter Rim (matching 03_rack_42u_closeup_expected.jpg) */}
                {(isAttacked || isIsolated) && (
                  <group>
                    <mesh position={[0, 0, 0.236]}>
                      <boxGeometry args={[0.8, 0.175, 0.012]} />
                      <meshStandardMaterial
                        color={isAttacked ? "#ef4444" : "#f59e0b"}
                        emissive={isAttacked ? "#ef4444" : "#f59e0b"}
                        emissiveIntensity={1.4}
                        transparent
                        opacity={0.38}
                      />
                    </mesh>
                    {!stageLocked && isFocused && rack.id === "Rack-A2" && (
                      <Html position={[0.48, 0.04, 0.28]} center zIndexRange={[4, 0]}>
                        <div className="pointer-events-none select-none whitespace-nowrap rounded border border-red-400/80 bg-slate-950/90 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-red-200 shadow">
                          18U · host-3
                        </div>
                      </Html>
                    )}
                  </group>
                )}
              </group>
            );
          })}
        </group>
      )}

      {/* Hinged Hexagonal Perforated Mesh Front Door (pivots on left hinge) */}
      {!isThermal && !isXray && (
        <group ref={doorPivotRef} position={[-RACK_W / 2 + 0.03, RACK_H / 2, RACK_D / 2]}>
          {/* Door perimeter steel frame */}
          <mesh position={[RACK_W / 2 - 0.03, RACK_H / 2 - 0.04, 0]} castShadow>
            <boxGeometry args={[RACK_W - 0.02, 0.06, 0.03]} />
            <meshStandardMaterial color="#1f252d" roughness={0.5} metalness={0.45} />
          </mesh>
          <mesh position={[RACK_W / 2 - 0.03, -RACK_H / 2 + 0.04, 0]} castShadow>
            <boxGeometry args={[RACK_W - 0.02, 0.06, 0.03]} />
            <meshStandardMaterial color="#1f252d" roughness={0.5} metalness={0.45} />
          </mesh>
          <mesh position={[0.02, 0, 0]} castShadow>
            <boxGeometry args={[0.06, RACK_H - 0.02, 0.03]} />
            <meshStandardMaterial color="#1f252d" roughness={0.5} metalness={0.45} />
          </mesh>
          <mesh position={[RACK_W - 0.08, 0, 0]} castShadow>
            <boxGeometry args={[0.06, RACK_H - 0.02, 0.03]} />
            <meshStandardMaterial color="#1f252d" roughness={0.5} metalness={0.45} />
          </mesh>
          {/* Perforated Hexagonal Mesh Pane */}
          <mesh position={[RACK_W / 2 - 0.03, 0, 0]}>
            <planeGeometry args={[RACK_W - 0.16, RACK_H - 0.14]} />
            <meshStandardMaterial
              color="#1c222a"
              alphaMap={hexTex.alphaMap}
              bumpMap={hexTex.bumpMap}
              bumpScale={0.01}
              alphaTest={0.28}
              side={THREE.DoubleSide}
              roughness={0.52}
              metalness={0.5}
            />
          </mesh>
          {/* Brushed metallic door handle */}
          <mesh position={[RACK_W - 0.085, 0.04, 0.024]}>
            <boxGeometry args={[0.022, 0.24, 0.022]} />
            <meshStandardMaterial color="#94a3b8" metalness={0.85} roughness={0.25} />
          </mesh>
        </group>
      )}
      </group>

      {/* Floating Minimal Engineering Callout */}
      {!stageLocked && <Html position={[0, RACK_H + 0.22, 0]} center zIndexRange={[4, 0]}>
        <div ref={labelRef} className="transition-opacity duration-200">
          <button
            onClick={(e) => {
              e.stopPropagation();
              onSelect();
            }}
            className={`flex select-none flex-col items-center whitespace-nowrap rounded border px-2 py-0.5 text-[11px] font-medium shadow-md transition ${
              isFocused
                ? "border-sky-400 bg-slate-900/95 text-sky-200 ring-2 ring-sky-400/30"
                : rack.status === "attack"
                  ? "border-red-500/90 bg-red-950/90 text-red-100"
                  : rack.status === "isolated"
                    ? "border-amber-500/90 bg-amber-950/90 text-amber-100"
                    : rack.status === "warning"
                      ? "border-purple-500/90 bg-purple-950/90 text-purple-100"
                      : "border-slate-500/70 bg-slate-900/85 text-slate-100 hover:border-sky-400"
            }`}
          >
            <span className="font-mono font-semibold tracking-tight">{rack.label}</span>
            {effectiveBadge && <span className="text-[9px] opacity-90">{effectiveBadge}</span>}
          </button>
        </div>
      </Html>}
    </group>
  );
}
