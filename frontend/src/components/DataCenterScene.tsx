import { useCallback, useEffect, useRef, useState } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { ContactShadows, Environment, Html, Lightformer } from "@react-three/drei";
import * as THREE from "three";
import { Compass, Footprints } from "lucide-react";
import { useI18n, type I18nKey } from "../i18n/i18n";
import type { LinkInfo, RackInfo, ViewMode } from "../types/protocol";
import { CameraRig } from "./scene/CameraRig";
import { DataCenterRoom } from "./scene/DataCenterRoom";
import { FiberLinkTube, StageTrafficRoute, ThermalCFDOverlay } from "./scene/FiberLinksAndThermal";
import { ServerRack42U } from "./scene/ServerRack42U";
import type { CameraMode, FpWaypointKey, OverviewPreset } from "./scene/constants";
import { RACK_COORDS, RACK_D, RACK_H, RACK_W } from "./scene/constants";


function FirstPersonCenterSelect({ onSelectRack }: { onSelectRack: (rackId: string) => void }) {
  const { camera, scene, gl } = useThree();
  useEffect(() => {
    const dom = gl.domElement;
    const onDown = (e: PointerEvent) => {
      if (document.pointerLockElement !== dom) return;
      if (e.button !== 0) return;
      const ray = new THREE.Raycaster();
      ray.setFromCamera(new THREE.Vector2(0, 0), camera);
      const hits = ray.intersectObjects(scene.children, true);
      for (const hit of hits) {
        let obj: THREE.Object3D | null = hit.object;
        while (obj) {
          const rid = obj.userData?.rackId;
          if (typeof rid === "string" && rid) {
            onSelectRack(rid);
            return;
          }
          obj = obj.parent;
        }
      }
    };
    dom.addEventListener("pointerdown", onDown);
    return () => dom.removeEventListener("pointerdown", onDown);
  }, [camera, scene, gl, onSelectRack]);
  return null;
}

interface Props {
  stageLocked?: boolean;
  stagePhase?: number;
  stagePair?: string | null;
  stageOutcome?: { destination: string; context: string | null; path?: LinkInfo; label: string; contextLabel?: string };
  lateralMode?: { active: boolean; isolated: boolean; phase?: number };
  recenter?: number;
  racks: RackInfo[];
  links: LinkInfo[];
  viewMode: ViewMode;
  focusedRack: string | null;
  onSelectRack: (rackId: string) => void;
  onResetCamera: () => void;
}

export function DataCenterScene({
  stageLocked = false,
  stagePhase,
  stagePair,
  stageOutcome,
  lateralMode,
  recenter,
  racks,
  links,
  viewMode,
  focusedRack,
  onSelectRack,
  onResetCamera,
}: Props) {
  const { t } = useI18n();
  const [cameraMode, setCameraMode] = useState<CameraMode>("overview");
  const [overviewPreset, setOverviewPreset] = useState<OverviewPreset>("iso");
  const [presetTrigger, setPresetTrigger] = useState(0);
  const [fpWaypoint, setFpWaypoint] = useState<FpWaypointKey>("entry");
  const [fpWaypointTrigger, setFpWaypointTrigger] = useState(0);
  const [isPointerLocked, setIsPointerLocked] = useState(false);
  const canvasElRef = useRef<HTMLCanvasElement | null>(null);

  const isFirstPerson = cameraMode === "firstPerson";

  const lockPointerNow = useCallback(() => {
    const dom = canvasElRef.current;
    if (!dom || document.pointerLockElement === dom) return;
    try {
      const p = dom.requestPointerLock?.() as unknown as Promise<void> | undefined;
      if (p && typeof p.catch === "function") p.catch(() => {});
    } catch {
      // ignore
    }
  }, []);

  // Keyboard shortcut 'V' toggles between Panoramic Overview and First-Person Walkthrough
  useEffect(() => {
    if (stageLocked) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.code === "KeyV") {
        setCameraMode((prev) => {
          const next = prev === "overview" ? "firstPerson" : "overview";
          if (next === "firstPerson") {
            lockPointerNow();
          } else if (document.pointerLockElement) {
            try {
              document.exitPointerLock?.();
            } catch {
              // ignore
            }
          }
          return next;
        });
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [lockPointerNow, stageLocked]);

  const handlePreset = (next: OverviewPreset) => {
    onResetCamera();
    setCameraMode("overview");
    setOverviewPreset(next);
    setPresetTrigger((n) => n + 1);
  };

  const handleFpWaypoint = (wp: FpWaypointKey) => {
    onResetCamera();
    setCameraMode("firstPerson");
    setFpWaypoint(wp);
    setFpWaypointTrigger((n) => n + 1);
  };

  return (
    <div className="relative h-full w-full select-none bg-[#1c232d]">
      <Canvas
        shadows="percentage"
        dpr={[1, 2]}
        camera={{ position: [8.8, 6.4, 9.2], fov: isFirstPerson ? 58 : 38 }}
        gl={{
          antialias: true,
          toneMapping: THREE.ACESFilmicToneMapping,
          toneMappingExposure: 1.06,
        }}
        onPointerMissed={() => {
          if (isFirstPerson) {
            if (!isPointerLocked) lockPointerNow();
          } else {
            onResetCamera();
          }
        }}
      >
        <color attach="background" args={["#1c232d"]} />
        {!isFirstPerson && <fog attach="fog" args={["#1c232d", 28, 64]} />}

        {/* 100% Offline Procedural Studio HDRI Reflections (No CDN) */}
        <Environment resolution={256} frames={1}>
          <Lightformer
            form="rect"
            intensity={2.2}
            position={[0, 8, 2]}
            rotation={[Math.PI / 2, 0, 0]}
            scale={[14, 10, 1]}
            color="#f8fafc"
          />
          <Lightformer
            form="rect"
            intensity={1.4}
            position={[8, 4, 6]}
            rotation={[0, -Math.PI / 4, 0]}
            scale={[8, 6, 1]}
            color="#ffffff"
          />
          <Lightformer
            form="rect"
            intensity={0.95}
            position={[-8, 3, -4]}
            rotation={[0, Math.PI / 3, 0]}
            scale={[8, 5, 1]}
            color="#dbeafe"
          />
          <Lightformer
            form="ring"
            intensity={0.6}
            position={[0, 2, -8]}
            scale={6}
            color="#cbd5e1"
          />
        </Environment>

        <ambientLight intensity={0.22} />
        <directionalLight
          position={[9, 14, 10]}
          intensity={1.55}
          castShadow
          shadow-mapSize={[2048, 2048]}
          shadow-camera-left={-11}
          shadow-camera-right={11}
          shadow-camera-top={11}
          shadow-camera-bottom={-11}
          shadow-bias={-0.0003}
          shadow-normalBias={0.02}
        />
        <directionalLight position={[-7, 8, -5]} intensity={0.55} color="#dbeafe" />

        <ContactShadows
          key={viewMode}
          position={[0, 0.004, 0]}
          opacity={0.4}
          scale={19}
          blur={2.1}
          far={3.5}
          frames={1}
        />

        <DataCenterRoom
          guided={stageLocked}
          viewMode={viewMode}
          isFirstPerson={isFirstPerson}
          frontLabel={t("aisleFront")}
          backLabel={t("aisleBack")}
        />

        {racks.map((rack) => (
          <ServerRack42U
            key={rack.id}
            rack={rack}
            viewMode={viewMode}
            stageLocked={stageLocked}
            lateralMode={lateralMode}
            isFocused={!stageOutcome && focusedRack === rack.id}
            isFirstPerson={isFirstPerson}
            badgeText={rack.badgeKey ? t(rack.badgeKey as I18nKey) : ""}
            onSelect={() => onSelectRack(rack.id)}
          />
        ))}

        {links.map((link) => (
          <FiberLinkTube key={link.id} link={link} subdued={Boolean(stageOutcome?.path)} />
        ))}
        {stageOutcome?.path && <StageTrafficRoute key={stageOutcome.path.id} link={stageOutcome.path}/>}
        {stageOutcome && [stageOutcome.destination, stageOutcome.context].map((id, i) => {
          const coords = id ? RACK_COORDS[id] : undefined;
          if (!id || !coords) return null;
          const [x, , z] = coords;
          return (
            <group key={id} position={[x, 0, z]}>
              {i === 0 && <mesh position={[0,RACK_H / 2 + .03,0]}>
                <boxGeometry args={[RACK_W + .07,RACK_H + .07,RACK_D + .07]}/>
                <meshBasicMaterial color="#a855f7" transparent opacity={.22} depthWrite={false}/>
              </mesh>}
              <Html position={[0, i ? 2.48 : 3.47, 0]} center zIndexRange={[9, 6]} style={{pointerEvents:"none"}}>
                <div className={i ? "gs-rack-context" : "gs-rack-outcome"}>
                  {id.replace("Rack-", "")} {i ? (stageOutcome.contextLabel ?? (stageOutcome.path ? "受保护业务柜" : "故障设备")) : stageOutcome.label}
                </div>
              </Html>
            </group>
          );
        })}

        <ThermalCFDOverlay racks={racks} viewMode={viewMode} isFirstPerson={isFirstPerson} />

        <FirstPersonCenterSelect onSelectRack={onSelectRack} />
        <CameraRig
          stagePhase={stagePhase}
          stagePair={stagePair}
          recenter={recenter}
          stageLocked={stageLocked}
          cameraMode={cameraMode}
          focusedRack={focusedRack}
          overviewPreset={overviewPreset}
          presetTrigger={presetTrigger}
          fpWaypoint={fpWaypoint}
          fpWaypointTrigger={fpWaypointTrigger}
          onPointerLockChange={setIsPointerLocked}
          onCanvasReady={(c) => {
            canvasElRef.current = c;
          }}
        />
      </Canvas>

      {/* Subtle First-Person Crosshair when Pointer Locked */}
      {isFirstPerson && isPointerLocked && (
        <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center">
          <div className="flex h-4 w-4 items-center justify-center rounded-full border border-white/45 bg-black/15">
            <div className="h-1 w-1 rounded-full bg-emerald-400/90" />
          </div>
        </div>
      )}

      {/* Top-right Dual-Perspective Toggle + Presets / Waypoints */}
      <div className="scene-chrome scene-chrome-top absolute right-3 top-3 z-20 flex flex-col items-end gap-1.5">
        <div className="flex items-center gap-2">
          {/* Primary Camera Mode Toggle: Overview vs First-Person */}
          <div className="cam-toggle flex items-center gap-0.5 rounded-lg border border-slate-700/80 bg-slate-900/90 p-1 backdrop-blur">
            <button
              onClick={() => setCameraMode("overview")}
              className={`flex items-center gap-1 rounded px-2.5 py-1 text-[11px] font-semibold transition ${
                !isFirstPerson
                  ? "bg-sky-600 text-white shadow"
                  : "text-slate-300 hover:bg-slate-800"
              }`}
            >
              <Compass className="h-3.5 w-3.5" />
              {t("camModeOverview")}
            </button>
            <button
              onClick={() => {
                onResetCamera();
                setCameraMode("firstPerson");
                setFpWaypointTrigger((n) => n + 1);
                lockPointerNow();
              }}
              className={`flex items-center gap-1 rounded px-2.5 py-1 text-[11px] font-semibold transition ${
                isFirstPerson
                  ? "bg-emerald-600 text-white shadow"
                  : "text-slate-300 hover:bg-slate-800"
              }`}
            >
              <Footprints className="h-3.5 w-3.5" />
              {t("camModeFirstPerson")}
            </button>
          </div>

          {/* Context-aware sub-presets */}
          {!isFirstPerson ? (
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
                  className={`rounded px-2 py-1 text-[11px] font-medium transition ${
                    !focusedRack && overviewPreset === key
                      ? "bg-sky-600 text-white"
                      : "text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          ) : (
            <div className="flex items-center gap-1 rounded-lg border border-slate-700/80 bg-slate-900/90 p-1 backdrop-blur">
              {(
                [
                  ["entry", t("fpWayEntry")],
                  ["aisle", t("fpWayAisle")],
                  ["rackA2", t("fpWayRackA2")],
                  ["crac", t("fpWayCrac")],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  onClick={() => handleFpWaypoint(key)}
                  className={`rounded px-2 py-1 text-[11px] font-medium transition ${
                    !focusedRack && fpWaypoint === key
                      ? "bg-emerald-600 text-white"
                      : "text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="pointer-events-none rounded bg-slate-900/75 px-2 py-0.5 text-[10px] text-slate-300">
          {isFirstPerson ? t("fpHint") : t("camHint")}
        </div>
        {isFirstPerson && (
          <div
            className={`pointer-events-none rounded border px-2 py-0.5 text-[10px] font-medium backdrop-blur ${
              isPointerLocked
                ? "border-emerald-500/40 bg-emerald-950/75 text-emerald-200"
                : "border-amber-500/40 bg-amber-950/75 text-amber-200"
            }`}
          >
            {isPointerLocked ? t("fpCursorLocked") : t("fpCursorUnlocked")}
          </div>
        )}
      </div>

      {/* Bottom-left compact Legend */}
      <div className="scene-chrome pointer-events-none absolute bottom-3 left-3 z-20">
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
          className="scene-chrome absolute bottom-3 right-3 z-20 rounded-md border border-slate-600 bg-slate-900/95 px-3 py-1.5 text-xs font-medium text-slate-200 shadow hover:border-sky-400 hover:text-sky-300"
        >
          {t("resetCamera")} ({focusedRack})
        </button>
      )}
    </div>
  );
}
