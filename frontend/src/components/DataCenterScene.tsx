import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Edges, Grid, Html, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { useI18n, type I18nKey } from "../i18n/i18n";
import type { LinkInfo, RackInfo, ViewMode } from "../types/protocol";

interface Props {
  racks: RackInfo[];
  links: LinkInfo[];
  viewMode: ViewMode;
  focusedRack: string | null;
  onSelectRack: (rackId: string) => void;
  onResetCamera: () => void;
}

const RACK_COORDS: Record<string, [number, number, number]> = {
  "Rack-A1": [-4.5, 0, 2.2],
  "Rack-A2": [-1.5, 0, 2.2],
  "Rack-A3": [1.5, 0, 2.2],
  "Rack-A4": [4.5, 0, 2.2],
  "Rack-B1": [-4.5, 0, -2.2],
  "Rack-B2": [-1.5, 0, -2.2],
  "Rack-B3": [1.5, 0, -2.2],
  "Rack-B4": [4.5, 0, -2.2],
};

function createFrontPanelTexture(status: RackInfo["status"], rackId: string): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 512;
  const ctx = canvas.getContext("2d")!;

  ctx.fillStyle = "#162033";
  ctx.fillRect(0, 0, 256, 512);

  // Brushed vertical mounting rails
  ctx.fillStyle = "#334155";
  ctx.fillRect(10, 8, 12, 496);
  ctx.fillRect(234, 8, 12, 496);

  for (let i = 0; i < 18; i++) {
    const y = 18 + i * 26;
    const isSwitch = i === 1;
    const isTargetHost = (rackId === "Rack-A2" && i === 10) || (rackId === "Rack-B3" && i === 7);

    ctx.fillStyle = isSwitch ? "#293548" : "#1e293b";
    ctx.fillRect(26, y, 204, 21);
    ctx.strokeStyle = "#475569";
    ctx.lineWidth = 1;
    ctx.strokeRect(26, y, 204, 21);

    ctx.fillStyle = "#0f172a";
    for (let b = 0; b < 6; b++) {
      ctx.fillRect(34 + b * 24, y + 5, 18, 11);
    }

    let ledColor = "#22c55e";
    if (status === "attack" && (isTargetHost || isSwitch)) ledColor = "#ef4444";
    else if (status === "isolated" && isTargetHost) ledColor = "#f59e0b";
    else if (status === "warning" && (isSwitch || isTargetHost)) ledColor = "#eab308";
    else if (status === "down") ledColor = "#64748b";

    ctx.fillStyle = ledColor;
    ctx.beginPath();
    ctx.arc(214, y + 10, 4, 0, Math.PI * 2);
    ctx.fill();
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  return tex;
}

function ServerRackMesh({
  rack,
  viewMode,
  isFocused,
  badgeText,
  onSelect,
}: {
  rack: RackInfo;
  viewMode: ViewMode;
  isFocused: boolean;
  badgeText: string;
  onSelect: () => void;
}) {
  const pos = RACK_COORDS[rack.id] || [0, 0, 0];
  const frontTex = useMemo(() => createFrontPanelTexture(rack.status, rack.id), [rack.status, rack.id]);

  useEffect(() => {
    return () => frontTex.dispose();
  }, [frontTex]);

  const accentColor =
    rack.status === "attack"
      ? "#ef4444"
      : rack.status === "isolated"
        ? "#f59e0b"
        : rack.status === "warning"
          ? "#a855f7"
          : rack.status === "down"
            ? "#64748b"
            : "#38bdf8";

  const isXray = viewMode === "xray";
  const isThermal = viewMode === "thermal";

  const thermalHex =
    rack.temp_out_c >= 33.8
      ? "#ef4444"
      : rack.temp_out_c >= 32.8
        ? "#f59e0b"
        : "#0ea5e9";

  const effectiveBadge = isThermal
    ? `${rack.temp_out_c.toFixed(1)}°C · ${rack.power_kw.toFixed(2)}kW`
    : badgeText;

  return (
    <group
      position={[pos[0], 1.35, pos[2]]}
      onClick={(e) => {
        e.stopPropagation();
        if (e.delta > 4) return;
        onSelect();
      }}
    >
      <mesh castShadow receiveShadow>
        <boxGeometry args={[1.15, 2.7, 1.35]} />
        {isXray ? (
          <meshStandardMaterial color="#1e3a5f" transparent opacity={0.16} depthWrite={false} />
        ) : isThermal ? (
          <meshStandardMaterial
            color={thermalHex}
            emissive={thermalHex}
            emissiveIntensity={rack.temp_out_c >= 33.8 ? 0.55 : 0.25}
            transparent
            opacity={0.85}
            roughness={0.45}
          />
        ) : (
          <meshStandardMaterial color="#273449" roughness={0.62} metalness={0.18} />
        )}
        <Edges
          scale={1.002}
          color={
            isFocused
              ? "#38bdf8"
              : isThermal
                ? thermalHex
                : rack.status !== "normal"
                  ? accentColor
                  : isXray
                    ? "#38bdf8"
                    : "#475569"
          }
        />
      </mesh>

      {!isXray && !isThermal && (
        <mesh position={[0, 0, rack.row === "A" ? 0.68 : -0.68]} rotation={[0, rack.row === "A" ? 0 : Math.PI, 0]}>
          <planeGeometry args={[1.05, 2.52]} />
          <meshStandardMaterial map={frontTex} roughness={0.5} metalness={0.15} />
        </mesh>
      )}

      {isXray && (
        <group>
          <mesh position={[0, 0.95, 0]}>
            <boxGeometry args={[0.92, 0.14, 0.96]} />
            <meshStandardMaterial
              color={rack.status === "attack" || rack.status === "warning" ? "#f59e0b" : "#38bdf8"}
              transparent
              opacity={0.8}
            />
          </mesh>
          <mesh position={[0, -0.15, 0]}>
            <boxGeometry args={[0.92, 0.28, 0.96]} />
            <meshStandardMaterial
              color={
                rack.status === "attack"
                  ? "#ef4444"
                  : rack.status === "isolated"
                    ? "#f59e0b"
                    : "#22c55e"
              }
              transparent
              opacity={0.8}
            />
          </mesh>
          <mesh position={[0, -0.55, 0]}>
            <boxGeometry args={[0.92, 0.28, 0.96]} />
            <meshStandardMaterial color="#22c55e" transparent opacity={0.6} />
          </mesh>
        </group>
      )}

      {/* Top status bar */}
      <mesh position={[0, 1.37, 0]}>
        <boxGeometry args={[1.08, 0.05, 1.28]} />
        <meshStandardMaterial
          color={rack.status === "normal" ? "#334155" : accentColor}
          emissive={rack.status === "normal" ? "#000000" : accentColor}
          emissiveIntensity={0.6}
        />
      </mesh>

      <Html position={[0, 1.65, 0]} center distanceFactor={11} zIndexRange={[10, 0]}>
        <button
          onClick={(e) => {
            e.stopPropagation();
            onSelect();
          }}
          className={`flex select-none flex-col items-center rounded border px-2 py-0.5 text-[11px] font-medium shadow-md transition whitespace-nowrap ${
            isFocused
              ? "border-sky-400 bg-slate-900/95 text-sky-200 ring-2 ring-sky-400/30"
              : rack.status === "attack"
                ? "border-red-500 bg-red-950/95 text-red-100"
                : rack.status === "isolated"
                  ? "border-amber-500 bg-amber-950/95 text-amber-100"
                  : rack.status === "warning"
                    ? "border-purple-500 bg-purple-950/95 text-purple-100"
                    : "border-slate-500/80 bg-slate-900/90 text-slate-100 hover:border-sky-400"
          }`}
        >
          <span className="font-mono font-semibold tracking-tight">{rack.label}</span>
          {effectiveBadge && <span className="text-[9px] opacity-90">{effectiveBadge}</span>}
        </button>
      </Html>
    </group>
  );
}

/**
 * Orthogonal Manhattan cable routing along overhead trays instead of messy diagonal air lines.
 */
function FiberLinkTube({ link }: { link: LinkInfo }) {
  const pulseRef = useRef<THREE.Mesh>(null);
  const src = RACK_COORDS[link.source_rack] || [0, 0, 0];
  const dst = RACK_COORDS[link.target_rack] || [0, 0, 0];
  const isPriority = link.state === "attack" || link.state === "diverted" || link.state === "scan";

  const { pathPoints, geometry } = useMemo(() => {
    const isEastWest = link.kind === "east_west";
    let pts: THREE.Vector3[];

    if (isEastWest) {
      // Lateral east-west scan visible directly between front-row racks
      pts = [
        new THREE.Vector3(src[0], 1.25, src[2] + 0.3),
        new THREE.Vector3(src[0], 1.55, src[2] + 0.8),
        new THREE.Vector3(dst[0], 1.55, dst[2] + 0.8),
        new THREE.Vector3(dst[0], 1.25, dst[2] + 0.3),
      ];
    } else {
      // Clean 90-degree orthogonal routing via overhead cable tray
      const trayY = link.kind === "scrubber" ? 3.22 : link.source_node === "spine1" || link.target_node === "spine1" ? 3.04 : 3.12;
      const zOffset = link.source_node === "spine2" || link.target_node === "spine2" ? 0.14 : -0.14;
      pts = [
        new THREE.Vector3(src[0], 2.7, src[2]),
        new THREE.Vector3(src[0], trayY, src[2] + zOffset),
        new THREE.Vector3(dst[0], trayY, src[2] + zOffset),
        new THREE.Vector3(dst[0], trayY, dst[2]),
        new THREE.Vector3(dst[0], 2.7, dst[2]),
      ];
    }

    const curve = new THREE.CatmullRomCurve3(pts, false, "catmullrom", 0.08);
    const radius = isPriority ? 0.042 : 0.015;
    const geom = new THREE.TubeGeometry(curve, 36, radius, 8, false);
    return { pathPoints: curve, geometry: geom };
  }, [src, dst, link.kind, link.source_node, link.target_node, isPriority]);

  useEffect(() => {
    return () => geometry.dispose();
  }, [geometry]);

  const color =
    link.state === "attack" || link.state === "scan"
      ? "#ef4444"
      : link.state === "diverted"
        ? "#a855f7"
        : link.state === "warning"
          ? "#f59e0b"
          : link.state === "down"
            ? "#475569"
            : "#10b981";

  const speed = isPriority ? 0.72 : 0.22;

  useFrame(({ clock }) => {
    if (!pulseRef.current || link.state === "down") return;
    const t = (clock.getElapsedTime() * speed) % 1;
    const pt = pathPoints.getPointAt(t);
    pulseRef.current.position.copy(pt);
  });

  return (
    <group>
      <mesh geometry={geometry}>
        <meshStandardMaterial
          color={color}
          emissive={color}
          emissiveIntensity={link.state === "down" ? 0.04 : isPriority ? 0.65 : 0.25}
          transparent
          opacity={link.state === "down" ? 0.22 : isPriority ? 0.95 : 0.45}
        />
      </mesh>
      {link.state !== "down" && (
        <mesh ref={pulseRef}>
          <sphereGeometry args={[isPriority ? 0.085 : 0.036, 10, 10]} />
          <meshBasicMaterial color="#ffffff" />
        </mesh>
      )}
    </group>
  );
}

function ArchitecturalRoom({ frontLabel, backLabel }: { frontLabel: string; backLabel: string }) {
  return (
    <group>
      {/* Raised Data Center Floor Slab */}
      <mesh position={[0, -0.1, 0]} receiveShadow>
        <boxGeometry args={[13.2, 0.2, 8.6]} />
        <meshStandardMaterial color="#334155" roughness={0.8} metalness={0.1} />
        <Edges color="#475569" />
      </mesh>

      {/* Outer Dark Backdrop Plane */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.21, 0]}>
        <planeGeometry args={[40, 40]} />
        <meshStandardMaterial color="#0f172a" roughness={0.95} />
      </mesh>

      {/* Raised Floor Tiles Grid */}
      <Grid
        position={[0, 0.005, 0]}
        args={[13.0, 8.4]}
        cellSize={0.65}
        cellThickness={0.7}
        cellColor="#475569"
        sectionSize={2.6}
        sectionThickness={1.2}
        sectionColor="#64748b"
        fadeDistance={30}
      />

      {/* Cutaway Back & Left Architectural Walls (Lowered & pushed out so never blocking views) */}
      <mesh position={[0, 1.55, -4.65]} receiveShadow>
        <boxGeometry args={[13.6, 3.3, 0.14]} />
        <meshStandardMaterial color="#1e293b" roughness={0.85} />
        <Edges color="#334155" />
      </mesh>
      <mesh position={[-6.85, 1.55, 0]} receiveShadow>
        <boxGeometry args={[0.14, 3.3, 9.2]} />
        <meshStandardMaterial color="#253349" roughness={0.85} />
        <Edges color="#334155" />
      </mesh>

      {/* Cold-Aisle Containment End Doorway (Aligned cleanly between rows at z=0) */}
      <group position={[5.45, 1.35, 0]}>
        <mesh>
          <boxGeometry args={[0.06, 2.7, 2.9]} />
          <meshStandardMaterial color="#38bdf8" transparent opacity={0.14} roughness={0.1} metalness={0.2} />
          <Edges color="#64748b" />
        </mesh>
        {/* Center door mullion */}
        <mesh position={[0, 0, 0]}>
          <boxGeometry args={[0.08, 2.7, 0.06]} />
          <meshStandardMaterial color="#475569" />
        </mesh>
      </group>

      {/* Overhead Cable Trays */}
      <group position={[0, 3.04, 0]}>
        <mesh position={[0, 0, 2.2]}>
          <boxGeometry args={[10.5, 0.06, 0.48]} />
          <meshStandardMaterial color="#475569" metalness={0.4} roughness={0.5} />
        </mesh>
        <mesh position={[0, 0, -2.2]}>
          <boxGeometry args={[10.5, 0.06, 0.48]} />
          <meshStandardMaterial color="#475569" metalness={0.4} roughness={0.5} />
        </mesh>
        {[-4.5, -1.5, 1.5, 4.5].map((x) => (
          <mesh key={x} position={[x, 0, 0]}>
            <boxGeometry args={[0.34, 0.05, 4.4]} />
            <meshStandardMaterial color="#475569" metalness={0.4} roughness={0.5} />
          </mesh>
        ))}
      </group>

      {/* Floor Row Identification Labels */}
      <Html position={[0, 0.05, 3.85]} center distanceFactor={14} zIndexRange={[5, 0]}>
        <div className="pointer-events-none select-none whitespace-nowrap rounded border border-slate-700/30 bg-slate-900/30 px-2.5 py-0.5 text-[10px] font-medium text-sky-300/85 opacity-55 backdrop-blur-[1px]">
          {frontLabel}
        </div>
      </Html>
      <Html position={[-1.2, 0.05, -4.05]} center distanceFactor={14} zIndexRange={[5, 0]}>
        <div className="pointer-events-none select-none whitespace-nowrap rounded border border-slate-700/30 bg-slate-900/30 px-2.5 py-0.5 text-[10px] font-medium text-slate-300/85 opacity-55 backdrop-blur-[1px]">
          {backLabel}
        </div>
      </Html>
    </group>
  );
}

type CameraPreset = "iso" | "top" | "front";

function CameraController({
  focusedRack,
  preset,
  presetTrigger,
}: {
  focusedRack: string | null;
  preset: CameraPreset;
  presetTrigger: number;
}) {
  const { camera } = useThree();
  const controlsRef = useRef<any>(null);
  const targetPos = useRef(new THREE.Vector3(10.5, 8.2, 10.8));
  const targetLook = useRef(new THREE.Vector3(0, 1.15, 0));
  const isAnimating = useRef(false);

  useEffect(() => {
    if (focusedRack && RACK_COORDS[focusedRack]) {
      const [rx, , rz] = RACK_COORDS[focusedRack];
      if (rz > 0) {
        // Front row: clean 3/4 view from front-right
        targetPos.current.set(rx + 2.4, 3.6, rz + 4.3);
      } else {
        // Back row: elevated view from open front aisle (+Z), NEVER behind the back wall
        targetPos.current.set(rx + 2.6, 4.4, rz + 5.2);
      }
      targetLook.current.set(rx, 1.35, rz);
      isAnimating.current = true;
    } else {
      if (preset === "top") {
        targetPos.current.set(0.01, 14.5, 0.8);
        targetLook.current.set(0, 0.8, 0);
      } else if (preset === "front") {
        targetPos.current.set(0, 3.8, 12.2);
        targetLook.current.set(0, 1.35, 0);
      } else {
        targetPos.current.set(10.5, 8.2, 10.8);
        targetLook.current.set(0, 1.15, 0);
      }
      isAnimating.current = true;
    }
  }, [focusedRack, preset, presetTrigger]);

  useFrame((_, delta) => {
    if (!isAnimating.current) return;
    const step = Math.min(1, delta * 4.5);
    camera.position.lerp(targetPos.current, step);
    if (controlsRef.current) {
      controlsRef.current.target.lerp(targetLook.current, step);
      controlsRef.current.update();
    }
    const camDist = camera.position.distanceTo(targetPos.current);
    const lookDist = controlsRef.current ? controlsRef.current.target.distanceTo(targetLook.current) : 0;
    if (camDist < 0.06 && lookDist < 0.06) {
      isAnimating.current = false;
    }
  });

  return (
    <OrbitControls
      ref={controlsRef}
      makeDefault
      enableDamping
      dampingFactor={0.08}
      enablePan
      enableZoom
      enableRotate
      maxPolarAngle={Math.PI / 2.05}
      minDistance={3.0}
      maxDistance={26}
      onStart={() => {
        // Immediately yield full camera control to the user on drag/zoom/pan
        isAnimating.current = false;
      }}
    />
  );
}

export function DataCenterScene({ racks, links, viewMode, focusedRack, onSelectRack, onResetCamera }: Props) {
  const { t } = useI18n();
  const [preset, setPreset] = useState<CameraPreset>("iso");
  const [presetTrigger, setPresetTrigger] = useState(0);

  const handlePreset = (next: CameraPreset) => {
    onResetCamera();
    setPreset(next);
    setPresetTrigger((n) => n + 1);
  };

  return (
    <div className="relative h-full w-full select-none bg-[#0f172a]">
      <Canvas
        shadows
        camera={{ position: [10.5, 8.2, 10.8], fov: 34 }}
        onPointerMissed={() => onResetCamera()}
      >
        <color attach="background" args={["#0f172a"]} />
        <fog attach="fog" args={["#0f172a", 20, 42]} />

        <hemisphereLight args={["#e0f2fe", "#1e293b", 1.15]} />
        <ambientLight intensity={0.65} />
        <directionalLight position={[10, 16, 12]} intensity={1.35} castShadow />
        <directionalLight position={[-8, 10, 8]} intensity={0.65} color="#bae6fd" />

        <ArchitecturalRoom frontLabel={t("aisleFront")} backLabel={t("aisleBack")} />

        {racks.map((rack) => (
          <ServerRackMesh
            key={rack.id}
            rack={rack}
            viewMode={viewMode}
            isFocused={focusedRack === rack.id}
            badgeText={rack.badgeKey ? t(rack.badgeKey as I18nKey) : ""}
            onSelect={() => onSelectRack(rack.id)}
          />
        ))}

        {links.map((link) => (
          <FiberLinkTube key={link.id} link={link} />
        ))}

        <CameraController focusedRack={focusedRack} preset={preset} presetTrigger={presetTrigger} />
      </Canvas>

      {/* Top-right Camera Presets + Free Control Hint */}
      <div className="absolute right-3 top-3 flex flex-col items-end gap-1.5">
        <div className="flex items-center gap-1 rounded-lg border border-slate-700/80 bg-slate-900/90 p-1 backdrop-blur">
          {(
            [
              ["iso", t("camIso")],
              ["top", t("camTop")],
              ["front", t("camFront")],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              onClick={() => handlePreset(key)}
              className={`rounded px-2.5 py-1 text-[11px] font-medium transition ${
                !focusedRack && preset === key
                  ? "bg-sky-600 text-white"
                  : "text-slate-300 hover:bg-slate-800"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="pointer-events-none rounded bg-slate-900/75 px-2 py-0.5 text-[10px] text-slate-400">
          {t("camHint")}
        </div>
      </div>

      {/* Bottom-left compact Legend */}
      <div className="pointer-events-none absolute bottom-3 left-3">
        <div className="rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-1.5 text-xs text-slate-300 backdrop-blur">
          <div className="flex flex-wrap items-center gap-3 text-[11px]">
            <span className="font-semibold text-slate-200">{t("legendTitle")}:</span>
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-3.5 rounded-full bg-emerald-500" /> {t("legNormal")}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-3.5 rounded-full bg-red-500" /> {t("legAttack")}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-3.5 rounded-full bg-purple-500" /> {t("legDiverted")}
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-3.5 rounded-full bg-slate-500" /> {t("legDown")}
            </span>
          </div>
          {viewMode === "thermal" && (
            <div className="mt-1.5 flex flex-wrap items-center gap-3 border-t border-slate-700/70 pt-1.5 text-[11px]">
              <span className="font-semibold text-amber-300">{t("thermalLegend")}:</span>
              <span className="flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-sky-500" /> {t("thermalCool")}
              </span>
              <span className="flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-amber-500" /> {t("thermalWarm")}
              </span>
              <span className="flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-red-500" /> {t("thermalHot")}
              </span>
            </div>
          )}
        </div>
      </div>

      {focusedRack && (
        <button
          onClick={onResetCamera}
          className="absolute bottom-3 right-3 rounded-md border border-slate-600 bg-slate-900/95 px-3 py-1.5 text-xs font-medium text-slate-200 shadow hover:border-sky-400 hover:text-sky-300"
        >
          {t("resetCamera")} ({focusedRack})
        </button>
      )}
    </div>
  );
}
