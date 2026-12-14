import { useMemo, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import { Html } from "@react-three/drei";
import * as THREE from "three";
import { RACK_COORDS, ROOM_FLOOR_D, ROOM_FLOOR_W } from "./constants";
import {
  getCeilingTileTextures,
  getCracHmiTexture,
  getFloorTileTextures,
  getPerforatedTileTextures,
} from "./textures";
import type { ViewMode } from "../../types/protocol";

interface Props {
  viewMode: ViewMode;
  isFirstPerson: boolean;
  frontLabel: string;
  backLabel: string;
}

const PEDESTAL_POSITIONS: [number, number][] = (() => {
  const pts: [number, number][] = [];
  const xs = [-7.7, -6.3, -4.9, -3.5, -2.1, -0.7, 0.7, 2.1, 3.5, 4.9, 6.3, 7.7];
  const zs = [-5.7, -4.3, -2.9, -1.45, 0.0, 1.45, 2.9, 4.3, 5.7];
  for (const x of xs) {
    pts.push([x, -5.7], [x, 5.7]);
  }
  for (const z of zs.slice(1, -1)) {
    pts.push([-7.7, z], [7.7, z]);
  }
  return pts;
})();

function CracUnit({
  position,
  rotationY,
  isClay,
}: {
  position: [number, number, number];
  rotationY: number;
  isClay: boolean;
}) {
  const hmiTex = useMemo(() => getCracHmiTexture(), []);
  const fanLeftRef = useRef<THREE.Group>(null);
  const fanRightRef = useRef<THREE.Group>(null);

  useFrame((_, delta) => {
    if (isClay) return;
    const spin = delta * 3.4;
    if (fanLeftRef.current) fanLeftRef.current.rotation.z -= spin;
    if (fanRightRef.current) fanRightRef.current.rotation.z -= spin;
  });

  const bodyColor = isClay ? "#dde3eb" : "#eef2f6";
  const doorColor = isClay ? "#d4dce6" : "#e5ebf2";
  const cornerColor = isClay ? "#9aa4b2" : "#334155";
  const louverColor = isClay ? "#8e99a8" : "#475569";
  const darkCavity = isClay ? "#475569" : "#0f172a";

  const renderFanAssembly = (xPos: number, ref: React.RefObject<THREE.Group>) => (
    <group position={[xPos, 0.56, 0.43]}>
      {/* Deep recessed fan cowl */}
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.27, 0.27, 0.06, 24]} />
        <meshStandardMaterial color={darkCavity} roughness={0.75} />
      </mesh>
      {/* Rotating 5-blade EC centrifugal impeller */}
      <group ref={ref} position={[0, 0, 0.015]}>
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <cylinderGeometry args={[0.07, 0.07, 0.03, 14]} />
          <meshStandardMaterial color="#94a3b8" metalness={0.78} roughness={0.28} />
        </mesh>
        {[0, 1, 2, 3, 4].map((b) => (
          <mesh
            key={b}
            rotation={[0, 0, (b * Math.PI * 2) / 5]}
            position={[
              Math.cos((b * Math.PI * 2) / 5) * 0.14,
              Math.sin((b * Math.PI * 2) / 5) * 0.14,
              0,
            ]}
          >
            <boxGeometry args={[0.16, 0.055, 0.014]} />
            <meshStandardMaterial color="#64748b" metalness={0.7} roughness={0.35} />
          </mesh>
        ))}
      </group>
      {/* Concentric steel safety guard rings */}
      {[0.12, 0.2, 0.26].map((r, i) => (
        <mesh key={i} position={[0, 0, 0.036]}>
          <torusGeometry args={[r, 0.006, 6, 24]} />
          <meshStandardMaterial color={cornerColor} metalness={0.65} roughness={0.35} />
        </mesh>
      ))}
    </group>
  );

  return (
    <group position={position} rotation={[0, rotationY, 0]}>
      {/* Recessed dark-steel vibration-isolation plinth (y: 0..0.10) */}
      <mesh position={[0, 0.05, 0]} castShadow receiveShadow>
        <boxGeometry args={[1.56, 0.1, 0.84]} />
        <meshStandardMaterial color="#1e293b" roughness={0.6} metalness={0.45} />
      </mesh>

      {/* Main pearl-white powder-coated enclosure (y: 0.10..2.38) */}
      <mesh position={[0, 1.24, 0]} castShadow receiveShadow>
        <boxGeometry args={[1.65, 2.28, 0.92]} />
        <meshStandardMaterial color={bodyColor} roughness={0.44} metalness={0.18} />
      </mesh>

      {/* Chamfered dark-anthracite vertical corner trim columns */}
      {[
        [-0.81, 0.44],
        [0.81, 0.44],
        [-0.81, -0.44],
        [0.81, -0.44],
      ].map(([cx, cz], i) => (
        <mesh key={i} position={[cx, 1.24, cz]} castShadow>
          <boxGeometry args={[0.055, 2.29, 0.055]} />
          <meshStandardMaterial color={cornerColor} roughness={0.45} metalness={0.5} />
        </mesh>
      ))}

      {/* Top return-air plenum hood (y: 2.38..2.72) */}
      <mesh position={[0, 2.55, 0]} castShadow>
        <boxGeometry args={[1.63, 0.34, 0.9]} />
        <meshStandardMaterial color={bodyColor} roughness={0.46} metalness={0.2} />
      </mesh>
      <mesh position={[0, 2.725, 0]}>
        <boxGeometry args={[1.66, 0.03, 0.93]} />
        <meshStandardMaterial color={cornerColor} roughness={0.42} metalness={0.45} />
      </mesh>

      {/* Split double front service doors + central vertical shadow reveal seam */}
      <mesh position={[-0.39, 1.24, 0.462]}>
        <boxGeometry args={[0.74, 2.18, 0.012]} />
        <meshStandardMaterial color={doorColor} roughness={0.42} metalness={0.22} />
      </mesh>
      <mesh position={[0.39, 1.24, 0.462]}>
        <boxGeometry args={[0.74, 2.18, 0.012]} />
        <meshStandardMaterial color={doorColor} roughness={0.42} metalness={0.22} />
      </mesh>
      <mesh position={[0, 1.24, 0.465]}>
        <boxGeometry args={[0.018, 2.2, 0.016]} />
        <meshStandardMaterial color="#1e293b" roughness={0.7} />
      </mesh>

      {/* 4 Metallic quarter-turn cam latches */}
      {[
        [-0.045, 1.55],
        [-0.045, 0.92],
        [0.045, 1.55],
        [0.045, 0.92],
      ].map(([lx, ly], i) => (
        <mesh key={i} position={[lx, ly, 0.474]}>
          <boxGeometry args={[0.022, 0.055, 0.014]} />
          <meshStandardMaterial color="#94a3b8" metalness={0.85} roughness={0.25} />
        </mesh>
      ))}

      {/* Upper Air Intake/Discharge Louver Chamber (recessed dark cavity + 10 angled aluminum louvers) */}
      <mesh position={[0, 1.98, 0.455]}>
        <boxGeometry args={[1.38, 0.56, 0.04]} />
        <meshStandardMaterial color={darkCavity} roughness={0.8} />
      </mesh>
      {Array.from({ length: 10 }).map((_, i) => (
        <mesh key={i} position={[0, 1.74 + i * 0.052, 0.474]} rotation={[0.38, 0, 0]}>
          <boxGeometry args={[1.32, 0.014, 0.04]} />
          <meshStandardMaterial color={louverColor} metalness={0.55} roughness={0.35} />
        </mesh>
      ))}

      {/* Lower Dual EC Centrifugal Fan Section + protective horizontal grille slats */}
      {renderFanAssembly(-0.39, fanLeftRef)}
      {renderFanAssembly(0.39, fanRightRef)}
      {Array.from({ length: 7 }).map((_, i) => (
        <mesh key={`slat-${i}`} position={[0, 0.25 + i * 0.1, 0.472]}>
          <boxGeometry args={[1.38, 0.014, 0.018]} />
          <meshStandardMaterial color={cornerColor} metalness={0.55} roughness={0.4} />
        </mesh>
      ))}

      {/* Industrial Control Bay (middle-right door) */}
      <group position={[0.41, 1.34, 0.472]}>
        {/* Recessed dark HMI bezel */}
        <mesh>
          <boxGeometry args={[0.42, 0.26, 0.016]} />
          <meshStandardMaterial color="#0f172a" roughness={0.3} metalness={0.5} />
        </mesh>
        {!isClay && (
          <mesh position={[0, 0, 0.01]}>
            <planeGeometry args={[0.38, 0.22]} />
            <meshStandardMaterial
              map={hmiTex}
              emissive="#0ea5e9"
              emissiveMap={hmiTex}
              emissiveIntensity={0.45}
              roughness={0.22}
            />
          </mesh>
        )}
        {/* Red & Yellow Rotary Main Power Isolator Switch */}
        <mesh position={[-0.29, -0.02, 0.008]}>
          <boxGeometry args={[0.085, 0.085, 0.014]} />
          <meshStandardMaterial color="#eab308" roughness={0.35} />
        </mesh>
        <mesh position={[-0.29, -0.02, 0.022]} rotation={[0, 0, 0.4]}>
          <boxGeometry args={[0.018, 0.055, 0.024]} />
          <meshStandardMaterial color="#dc2626" roughness={0.35} />
        </mesh>
        {/* 3-color vertical stack pilot lights */}
        {[
          [0.14, "#22c55e"],
          [0.10, "#f59e0b"],
          [0.06, "#64748b"],
        ].map(([py, col], idx) => (
          <mesh key={idx} position={[0.25, py as number, 0.01]}>
            <sphereGeometry args={[0.012, 8, 8]} />
            <meshStandardMaterial
              color={isClay ? "#94a3b8" : (col as string)}
              emissive={isClay || idx > 0 ? "#000000" : (col as string)}
              emissiveIntensity={0.95}
            />
          </mesh>
        ))}
        {/* Brushed aluminum model nameplate */}
        <mesh position={[0, 0.165, 0.004]}>
          <boxGeometry args={[0.42, 0.032, 0.006]} />
          <meshStandardMaterial color="#cbd5e1" metalness={0.82} roughness={0.25} />
        </mesh>
      </group>

      {/* Chilled-Water / Refrigerant Piping Assembly exiting top rear */}
      {[
        [-0.45, "#0284c7"],
        [-0.25, "#dc2626"],
      ].map(([px, bandCol], idx) => (
        <group key={idx} position={[px as number, 2.72, -0.18]}>
          <mesh position={[0, 0.28, 0]} castShadow>
            <cylinderGeometry args={[0.036, 0.036, 0.56, 12]} />
            <meshStandardMaterial color="#94a3b8" metalness={0.78} roughness={0.28} />
          </mesh>
          {/* Color-coded supply/return insulation collar */}
          <mesh position={[0, 0.24, 0]}>
            <cylinderGeometry args={[0.044, 0.044, 0.12, 12]} />
            <meshStandardMaterial color={isClay ? "#cbd5e1" : (bandCol as string)} roughness={0.45} />
          </mesh>
          {/* Rear elbow toward perimeter wall */}
          <mesh position={[0, 0.56, -0.18]} rotation={[Math.PI / 2, 0, 0]} castShadow>
            <cylinderGeometry args={[0.036, 0.036, 0.36, 12]} />
            <meshStandardMaterial color="#94a3b8" metalness={0.78} roughness={0.28} />
          </mesh>
          {/* Brass/white pressure gauge dial */}
          <mesh position={[0, 0.38, 0.048]} rotation={[Math.PI / 2, 0, 0]}>
            <cylinderGeometry args={[0.035, 0.035, 0.02, 14]} />
            <meshStandardMaterial color="#f8fafc" roughness={0.3} />
          </mesh>
        </group>
      ))}
    </group>
  );
}

function PduCabinet({
  position,
  isClay,
}: {
  position: [number, number, number];
  isClay: boolean;
}) {
  return (
    <group position={position}>
      {/* Plinth */}
      <mesh position={[0, 0.05, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.92, 0.1, 0.8]} />
        <meshStandardMaterial color="#1e293b" roughness={0.6} metalness={0.45} />
      </mesh>
      <mesh position={[0, 1.12, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.96, 2.05, 0.86]} />
        <meshStandardMaterial color={isClay ? "#cfd6e0" : "#8b94a0"} roughness={0.46} metalness={0.44} />
      </mesh>
      {/* Front door + corner trims */}
      <mesh position={[0, 1.12, 0.435]}>
        <boxGeometry args={[0.84, 1.92, 0.015]} />
        <meshStandardMaterial color={isClay ? "#c6ced9" : "#78828e"} roughness={0.44} metalness={0.45} />
      </mesh>
      {/* Digital power meter + rotary breaker */}
      <mesh position={[0, 1.58, 0.448]}>
        <boxGeometry args={[0.28, 0.18, 0.014]} />
        <meshStandardMaterial color="#0f172a" roughness={0.25} />
      </mesh>
      {!isClay && (
        <mesh position={[0, 1.58, 0.457]}>
          <planeGeometry args={[0.22, 0.12]} />
          <meshStandardMaterial color="#0369a1" emissive="#0ea5e9" emissiveIntensity={0.45} />
        </mesh>
      )}
      <mesh position={[0.28, 1.08, 0.45]}>
        <boxGeometry args={[0.045, 0.18, 0.032]} />
        <meshStandardMaterial color="#1e293b" roughness={0.4} metalness={0.6} />
      </mesh>
      {/* Twin overhead steel busway conduits */}
      {[-0.18, 0.18].map((bx, i) => (
        <mesh key={i} position={[bx, 2.65, 0]} castShadow>
          <cylinderGeometry args={[0.042, 0.042, 1.05, 12]} />
          <meshStandardMaterial color={isClay ? "#bcc5d1" : "#64748b"} metalness={0.68} roughness={0.34} />
        </mesh>
      ))}
    </group>
  );
}

function ColdAisleContainment({
  isClay,
  isFirstPerson,
}: {
  isClay: boolean;
  isFirstPerson: boolean;
}) {
  const { camera } = useThree();
  const rightLeftDoorRef = useRef<THREE.Group>(null);
  const rightRightDoorRef = useRef<THREE.Group>(null);
  const leftLeftDoorRef = useRef<THREE.Group>(null);
  const leftRightDoorRef = useRef<THREE.Group>(null);

  const frameColor = isClay ? "#cfd7e2" : "#c8d2de";
  const frameRough = isClay ? 0.72 : 0.28;
  const frameMetal = isClay ? 0.1 : 0.78;

  // Smooth auto-sliding doors when First-Person camera approaches either end
  useFrame((_, delta) => {
    const step = Math.min(1, delta * 5.5);
    const distRight = Math.hypot(camera.position.x - 3.05, camera.position.z - 0);
    const distLeft = Math.hypot(camera.position.x + 3.05, camera.position.z - 0);

    const openRight = isFirstPerson && distRight < 2.6 ? 0.68 : 0;
    const openLeft = isFirstPerson && distLeft < 2.6 ? 0.68 : 0;

    if (rightLeftDoorRef.current && rightRightDoorRef.current) {
      rightLeftDoorRef.current.position.z = THREE.MathUtils.lerp(
        rightLeftDoorRef.current.position.z,
        -0.72 - openRight,
        step
      );
      rightRightDoorRef.current.position.z = THREE.MathUtils.lerp(
        rightRightDoorRef.current.position.z,
        0.72 + openRight,
        step
      );
    }
    if (leftLeftDoorRef.current && leftRightDoorRef.current) {
      leftLeftDoorRef.current.position.z = THREE.MathUtils.lerp(
        leftLeftDoorRef.current.position.z,
        -0.72 - openLeft,
        step
      );
      leftRightDoorRef.current.position.z = THREE.MathUtils.lerp(
        leftRightDoorRef.current.position.z,
        0.72 + openLeft,
        step
      );
    }
  });

  const renderDoorEnd = (
    xPos: number,
    leftRef: React.RefObject<THREE.Group>,
    rightRef: React.RefObject<THREE.Group>
  ) => (
    <group position={[xPos, 0, 0]}>
      {/* Aluminum portal frame */}
      <mesh position={[0, 1.15, -1.46]} castShadow>
        <boxGeometry args={[0.09, 2.3, 0.09]} />
        <meshStandardMaterial color={frameColor} metalness={frameMetal} roughness={frameRough} />
      </mesh>
      <mesh position={[0, 1.15, 1.46]} castShadow>
        <boxGeometry args={[0.09, 2.3, 0.09]} />
        <meshStandardMaterial color={frameColor} metalness={frameMetal} roughness={frameRough} />
      </mesh>
      <mesh position={[0, 2.26, 0]} castShadow>
        <boxGeometry args={[0.1, 0.1, 3.02]} />
        <meshStandardMaterial color={frameColor} metalness={frameMetal} roughness={frameRough} />
      </mesh>
      {/* Left sliding glass leaf */}
      <group ref={leftRef} position={[0, 1.11, -0.72]}>
        <mesh>
          <boxGeometry args={[0.025, 2.18, 1.4]} />
          <meshPhysicalMaterial
            color={isClay ? "#e2e8f0" : "#cce7f8"}
            transparent
            opacity={isClay ? 0.22 : 0.24}
            roughness={0.12}
            metalness={0.08}
            depthWrite={false}
          />
        </mesh>
        <mesh position={[0, 0, 0.68]}>
          <boxGeometry args={[0.04, 2.18, 0.05]} />
          <meshStandardMaterial color={frameColor} metalness={frameMetal} roughness={frameRough} />
        </mesh>
        <mesh position={[0.04, 0, 0.58]}>
          <boxGeometry args={[0.02, 0.36, 0.02]} />
          <meshStandardMaterial color="#94a3b8" metalness={0.85} roughness={0.25} />
        </mesh>
      </group>
      {/* Right sliding glass leaf */}
      <group ref={rightRef} position={[0, 1.11, 0.72]}>
        <mesh>
          <boxGeometry args={[0.025, 2.18, 1.4]} />
          <meshPhysicalMaterial
            color={isClay ? "#e2e8f0" : "#cce7f8"}
            transparent
            opacity={isClay ? 0.22 : 0.24}
            roughness={0.12}
            metalness={0.08}
            depthWrite={false}
          />
        </mesh>
        <mesh position={[0, 0, -0.68]}>
          <boxGeometry args={[0.04, 2.18, 0.05]} />
          <meshStandardMaterial color={frameColor} metalness={frameMetal} roughness={frameRough} />
        </mesh>
        <mesh position={[0.04, 0, -0.58]}>
          <boxGeometry args={[0.02, 0.36, 0.02]} />
          <meshStandardMaterial color="#94a3b8" metalness={0.85} roughness={0.25} />
        </mesh>
      </group>
    </group>
  );

  return (
    <group>
      {/* Roof skylight longitudinal beams */}
      <mesh position={[0, 2.28, -1.46]} castShadow>
        <boxGeometry args={[6.1, 0.07, 0.07]} />
        <meshStandardMaterial color={frameColor} metalness={frameMetal} roughness={frameRough} />
      </mesh>
      <mesh position={[0, 2.28, 1.46]} castShadow>
        <boxGeometry args={[6.1, 0.07, 0.07]} />
        <meshStandardMaterial color={frameColor} metalness={frameMetal} roughness={frameRough} />
      </mesh>
      {/* 4 Skylight cross mullions + transparent glass bays + recessed linear LEDs */}
      {[-2.28, -0.76, 0.76, 2.28].map((bx, i) => (
        <group key={i} position={[bx, 2.29, 0]}>
          <mesh position={[0.76, 0, 0]}>
            <boxGeometry args={[0.05, 0.06, 2.9]} />
            <meshStandardMaterial color={frameColor} metalness={frameMetal} roughness={frameRough} />
          </mesh>
          <mesh>
            <boxGeometry args={[1.48, 0.02, 2.86]} />
            <meshPhysicalMaterial
              color={isClay ? "#e2e8f0" : "#dbeafe"}
              transparent
              opacity={0.2}
              roughness={0.15}
              depthWrite={false}
            />
          </mesh>
          <mesh position={[0, -0.025, 0]}>
            <boxGeometry args={[1.05, 0.02, 0.07]} />
            <meshStandardMaterial
              color="#f8fafc"
              emissive="#e0f2fe"
              emissiveIntensity={isClay ? 0.3 : 1.15}
            />
          </mesh>
        </group>
      ))}
      {renderDoorEnd(3.05, rightLeftDoorRef, rightRightDoorRef)}
      {renderDoorEnd(-3.05, leftLeftDoorRef, leftRightDoorRef)}
    </group>
  );
}

function OverheadCableTrays({ isClay }: { isClay: boolean }) {
  const steelColor = isClay ? "#cdd5df" : "#6b7785";
  const yellowColor = isClay ? "#d6dce4" : "#eab308";

  const rowRungsX = useMemo(() => {
    const arr: number[] = [];
    for (let x = -4.1; x <= 4.11; x += 0.24) arr.push(Number(x.toFixed(2)));
    return arr;
  }, []);

  const crossRungsZ = useMemo(() => {
    const arr: number[] = [];
    for (let z = -1.95; z <= 1.96; z += 0.24) arr.push(Number(z.toFixed(2)));
    return arr;
  }, []);

  return (
    <group>
      {/* Main Steel Ladder Trays above Row A & Row B (y = 2.86) */}
      {[2.10, -2.10].map((rz, idx) => (
        <group key={idx} position={[0, 2.86, rz]}>
          <mesh position={[0, 0, -0.22]} castShadow>
            <boxGeometry args={[8.4, 0.06, 0.03]} />
            <meshStandardMaterial color={steelColor} metalness={isClay ? 0.1 : 0.65} roughness={0.42} />
          </mesh>
          <mesh position={[0, 0, 0.22]} castShadow>
            <boxGeometry args={[8.4, 0.06, 0.03]} />
            <meshStandardMaterial color={steelColor} metalness={isClay ? 0.1 : 0.65} roughness={0.42} />
          </mesh>
          {rowRungsX.map((rx) => (
            <mesh key={rx} position={[rx, -0.015, 0]}>
              <boxGeometry args={[0.025, 0.02, 0.42]} />
              <meshStandardMaterial color={steelColor} metalness={isClay ? 0.1 : 0.6} roughness={0.45} />
            </mesh>
          ))}
          {/* Threaded suspension rods rising to ceiling (y = 3.85) */}
          {[-3.8, -1.3, 1.3, 3.8].map((sx) => (
            <group key={sx}>
              <mesh position={[sx, 0.48, -0.22]}>
                <cylinderGeometry args={[0.01, 0.01, 0.96, 6]} />
                <meshStandardMaterial color={steelColor} metalness={0.7} roughness={0.35} />
              </mesh>
              <mesh position={[sx, 0.48, 0.22]}>
                <cylinderGeometry args={[0.01, 0.01, 0.96, 6]} />
                <meshStandardMaterial color={steelColor} metalness={0.7} roughness={0.35} />
              </mesh>
            </group>
          ))}
        </group>
      ))}

      {/* Cross-aisle ladder bridges aligned with each rack column */}
      {[-2.28, -0.76, 0.76, 2.28].map((cx) => (
        <group key={cx} position={[cx, 2.86, 0]}>
          <mesh position={[-0.18, 0, 0]} castShadow>
            <boxGeometry args={[0.025, 0.055, 4.2]} />
            <meshStandardMaterial color={steelColor} metalness={isClay ? 0.1 : 0.65} roughness={0.42} />
          </mesh>
          <mesh position={[0.18, 0, 0]} castShadow>
            <boxGeometry args={[0.025, 0.055, 4.2]} />
            <meshStandardMaterial color={steelColor} metalness={isClay ? 0.1 : 0.65} roughness={0.42} />
          </mesh>
          {crossRungsZ.map((cz) => (
            <mesh key={cz} position={[0, -0.015, cz]}>
              <boxGeometry args={[0.34, 0.018, 0.022]} />
              <meshStandardMaterial color={steelColor} metalness={isClay ? 0.1 : 0.6} roughness={0.45} />
            </mesh>
          ))}
        </group>
      ))}

      {/* Industrial Safety-Yellow Fiber Optic Raceway (y = 2.58) */}
      {[1.88, -1.88].map((rz, idx) => (
        <group key={`y-${idx}`} position={[0, 2.58, rz]}>
          <mesh castShadow>
            <boxGeometry args={[6.2, 0.06, 0.16]} />
            <meshStandardMaterial color={yellowColor} roughness={0.38} metalness={0.12} />
          </mesh>
        </group>
      ))}
      {/* Waterfall drop-outs entering each rack roof */}
      {Object.entries(RACK_COORDS).map(([id, [rx, , rz]]) => (
        <mesh
          key={`drop-${id}`}
          position={[rx, 2.44, rz > 0 ? rz - 0.2 : rz + 0.2]}
          castShadow
        >
          <boxGeometry args={[0.14, 0.26, 0.12]} />
          <meshStandardMaterial color={yellowColor} roughness={0.4} metalness={0.1} />
        </mesh>
      ))}
    </group>
  );
}

export function DataCenterRoom({ viewMode, isFirstPerson, frontLabel, backLabel }: Props) {
  const isClay = viewMode === "thermal";
  const floorTex = useMemo(() => getFloorTileTextures(), []);
  const perfTex = useMemo(() => getPerforatedTileTextures(), []);
  const ceilTex = useMemo(() => getCeilingTileTextures(), []);

  const wallColor = isClay ? "#e4e9ef" : "#dfe5ec";
  const wallCapColor = isClay ? "#c6cfd9" : "#b9c2ce";

  return (
    <group>
      {/* Concrete subfloor slab */}
      <mesh position={[0, -0.52, 0]} receiveShadow>
        <boxGeometry args={[ROOM_FLOOR_W + 0.18, 0.2, ROOM_FLOOR_D + 0.18]} />
        <meshStandardMaterial color={isClay ? "#b5bec9" : "#78828e"} roughness={0.88} />
      </mesh>

      {/* Dark underfloor plenum chamber */}
      <mesh position={[0, -0.23, 0]}>
        <boxGeometry args={[ROOM_FLOOR_W - 0.22, 0.36, ROOM_FLOOR_D - 0.22]} />
        <meshStandardMaterial color={isClay ? "#334155" : "#18202c"} roughness={0.9} />
      </mesh>

      {/* Visible steel raised-floor pedestals along cutaway perimeter */}
      {PEDESTAL_POSITIONS.map(([px, pz], idx) => (
        <group key={idx} position={[px, -0.23, pz]}>
          <mesh>
            <cylinderGeometry args={[0.025, 0.025, 0.38, 8]} />
            <meshStandardMaterial color="#94a3b8" metalness={0.75} roughness={0.32} />
          </mesh>
          <mesh position={[0, -0.18, 0]}>
            <boxGeometry args={[0.1, 0.02, 0.1]} />
            <meshStandardMaterial color="#64748b" metalness={0.7} roughness={0.4} />
          </mesh>
        </group>
      ))}

      {/* Anti-static raised floor deck (top surface at y = 0.0) */}
      <mesh position={[0, -0.025, 0]} receiveShadow>
        <boxGeometry args={[ROOM_FLOOR_W, 0.05, ROOM_FLOOR_D]} />
        <meshStandardMaterial
          map={isClay ? null : floorTex.map}
          bumpMap={isClay ? null : floorTex.bumpMap}
          bumpScale={0.008}
          roughnessMap={isClay ? null : floorTex.roughnessMap}
          color={isClay ? "#e1e7ee" : "#ffffff"}
          roughness={isClay ? 0.8 : 0.62}
          metalness={0.06}
        />
      </mesh>

      {/* Perforated cold-air floor tiles inside central cold aisle & Row A service aisle */}
      {[-2.28, -0.76, 0.76, 2.28].map((x) => (
        <group key={`perf-${x}`}>
          <mesh position={[x, 0.003, -0.68]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
            <planeGeometry args={[0.72, 0.72]} />
            <meshStandardMaterial
              map={perfTex.map}
              bumpMap={perfTex.bumpMap}
              bumpScale={0.012}
              color={isClay ? "#d4dce6" : "#ffffff"}
              roughness={0.55}
              metalness={0.25}
            />
          </mesh>
          <mesh position={[x, 0.003, 0.68]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
            <planeGeometry args={[0.72, 0.72]} />
            <meshStandardMaterial
              map={perfTex.map}
              bumpMap={perfTex.bumpMap}
              bumpScale={0.012}
              color={isClay ? "#d4dce6" : "#ffffff"}
              roughness={0.55}
              metalness={0.25}
            />
          </mesh>
          <mesh position={[x, 0.003, 3.18]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
            <planeGeometry args={[0.72, 0.72]} />
            <meshStandardMaterial
              map={perfTex.map}
              bumpMap={perfTex.bumpMap}
              bumpScale={0.012}
              color={isClay ? "#d4dce6" : "#ffffff"}
              roughness={0.55}
              metalness={0.25}
            />
          </mesh>
        </group>
      ))}

      {/* Back & Left Architectural Cutaway Walls (Height 3.85m) */}
      <group>
        {/* Back wall (z = -5.95) */}
        <mesh position={[0, 1.925, -5.95]} receiveShadow castShadow>
          <boxGeometry args={[ROOM_FLOOR_W + 0.18, 3.85, 0.14]} />
          <meshStandardMaterial color={wallColor} roughness={0.86} />
        </mesh>
        <mesh position={[0, 3.86, -5.95]}>
          <boxGeometry args={[ROOM_FLOOR_W + 0.2, 0.03, 0.16]} />
          <meshStandardMaterial color={wallCapColor} roughness={0.7} />
        </mesh>
        <mesh position={[0, 0.06, -5.87]}>
          <boxGeometry args={[ROOM_FLOOR_W, 0.12, 0.02]} />
          <meshStandardMaterial color="#475569" roughness={0.75} />
        </mesh>

        {/* Left wall (x = -7.95) */}
        <mesh position={[-7.95, 1.925, 0]} receiveShadow castShadow>
          <boxGeometry args={[0.14, 3.85, ROOM_FLOOR_D + 0.18]} />
          <meshStandardMaterial color={wallColor} roughness={0.86} />
        </mesh>
        <mesh position={[-7.95, 3.86, 0]}>
          <boxGeometry args={[0.16, 0.03, ROOM_FLOOR_D + 0.2]} />
          <meshStandardMaterial color={wallCapColor} roughness={0.7} />
        </mesh>
        <mesh position={[-7.87, 0.06, 0]}>
          <boxGeometry args={[0.02, 0.12, ROOM_FLOOR_D]} />
          <meshStandardMaterial color="#475569" roughness={0.75} />
        </mesh>
      </group>

      {/* First-Person Full Room Enclosure (Right wall, Front wall, Drop-Ceiling + Linear Troffers) */}
      {isFirstPerson && (
        <group>
          <mesh position={[7.95, 1.925, 0]} receiveShadow>
            <boxGeometry args={[0.14, 3.85, ROOM_FLOOR_D + 0.18]} />
            <meshStandardMaterial color={wallColor} roughness={0.86} />
          </mesh>
          <mesh position={[0, 1.925, 5.95]} receiveShadow>
            <boxGeometry args={[ROOM_FLOOR_W + 0.18, 3.85, 0.14]} />
            <meshStandardMaterial color={wallColor} roughness={0.86} />
          </mesh>
          {/* Acoustic Drop-Ceiling at y = 3.85 */}
          <mesh position={[0, 3.85, 0]} rotation={[Math.PI / 2, 0, 0]}>
            <planeGeometry args={[ROOM_FLOOR_W, ROOM_FLOOR_D]} />
            <meshStandardMaterial map={ceilTex} roughness={0.88} />
          </mesh>
          {/* 9 Linear Ceiling LED Troffer Lights */}
          {[-4.6, 0, 4.6].map((lx) =>
            [-3.8, 0, 3.8].map((lz) => (
              <mesh key={`ceil-${lx}-${lz}`} position={[lx, 3.83, lz]}>
                <boxGeometry args={[1.8, 0.02, 0.26]} />
                <meshStandardMaterial color="#ffffff" emissive="#e0f2fe" emissiveIntensity={1.2} />
              </mesh>
            ))
          )}
        </group>
      )}

      {/* Central Cold-Aisle Containment Pod */}
      <ColdAisleContainment isClay={isClay} isFirstPerson={isFirstPerson} />

      {/* 2x High-Detail CRAC Precision Cooling Units + 1x PDU Cabinet */}
      <CracUnit position={[-6.85, 0, 0.0]} rotationY={Math.PI / 2} isClay={isClay} />
      <CracUnit position={[4.55, 0, -5.10]} rotationY={0} isClay={isClay} />
      <PduCabinet position={[6.35, 0, -5.10]} isClay={isClay} />

      {/* Overhead Ladder Trays + Industrial Yellow Fiber Raceway */}
      <OverheadCableTrays isClay={isClay} />

      {/* Overview-only subtle floor row labels */}
      {!isFirstPerson && (
        <>
          <Html position={[0, 0.03, 4.45]} center zIndexRange={[3, 0]}>
            <div className="pointer-events-none select-none whitespace-nowrap rounded border border-slate-600/40 bg-slate-900/55 px-2.5 py-0.5 text-[10px] font-medium text-slate-200 backdrop-blur-[2px]">
              {frontLabel}
            </div>
          </Html>
          <Html position={[0, 0.03, -4.25]} center zIndexRange={[3, 0]}>
            <div className="pointer-events-none select-none whitespace-nowrap rounded border border-slate-600/40 bg-slate-900/55 px-2.5 py-0.5 text-[10px] font-medium text-slate-200 backdrop-blur-[2px]">
              {backLabel}
            </div>
          </Html>
        </>
      )}
    </group>
  );
}
