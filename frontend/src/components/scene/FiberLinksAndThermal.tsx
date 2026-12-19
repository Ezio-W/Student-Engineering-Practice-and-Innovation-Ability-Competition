import { useEffect, useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { Html } from "@react-three/drei";
import * as THREE from "three";
import { RACK_COORDS } from "./constants";
import type { LinkInfo, RackInfo, ViewMode } from "../../types/protocol";

const FIBER_VERT = `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const FIBER_FRAG = `
  uniform float uTime;
  uniform float uSpeed;
  uniform vec3 uColor;
  uniform float uOpacity;
  uniform float uPulseBoost;
  varying vec2 vUv;

  void main() {
    float wave = fract(vUv.x * 2.5 - uTime * uSpeed);
    float pulse = smoothstep(0.68, 0.96, wave) * (1.0 - smoothstep(0.96, 1.0, wave));
    vec3 col = uColor * (0.75 + pulse * uPulseBoost);
    gl_FragColor = vec4(col, uOpacity);
  }
`;

export function FiberLinkTube({ link, subdued = false }: { link: LinkInfo; subdued?: boolean }) {
  const src = RACK_COORDS[link.source_rack] || [0, 0, 0];
  const dst = RACK_COORDS[link.target_rack] || [0, 0, 0];
  const isPriority = link.state === "attack" || link.state === "diverted" || link.state === "scan";

  const geometry = useMemo(() => {
    const isEastWest = link.kind === "east_west";
    let pts: THREE.Vector3[];

    if (isEastWest) {
      // Lateral east-west scan cleanly visible along cold-aisle front face (18U height)
      const srcDir = src[2] > 0 ? -1 : 1;
      const dstDir = dst[2] > 0 ? -1 : 1;
      pts = [
        new THREE.Vector3(src[0], 1.0, src[2] + srcDir * 0.56),
        new THREE.Vector3(src[0], 1.06, src[2] + srcDir * 0.82),
        new THREE.Vector3(dst[0], 1.06, dst[2] + dstDir * 0.82),
        new THREE.Vector3(dst[0], 1.0, dst[2] + dstDir * 0.56),
      ];
    } else {
      // Clean 90-degree routing nestled INSIDE the overhead cable trays & waterfall drops
      const trayY =
        link.kind === "scrubber"
          ? 3.04
          : link.source_node === "spine1" || link.target_node === "spine1"
            ? 2.94
            : 2.99;
      const zLane = link.source_node === "spine2" || link.target_node === "spine2" ? 0.08 : -0.08;
      pts = [
        new THREE.Vector3(src[0], 2.28, src[2]),
        new THREE.Vector3(src[0], trayY, src[2] + zLane),
        new THREE.Vector3(dst[0], trayY, src[2] + zLane),
        new THREE.Vector3(dst[0], trayY, dst[2]),
        new THREE.Vector3(dst[0], 2.28, dst[2]),
      ];
    }

    const curve = new THREE.CatmullRomCurve3(pts, false, "catmullrom", 0.06);
    const radius = isPriority ? 0.026 : 0.011;
    return new THREE.TubeGeometry(curve, 38, radius, 8, false);
  }, [src, dst, link.kind, link.source_node, link.target_node, isPriority]);

  const colorHex =
    link.state === "attack" || link.state === "scan"
      ? "#ef4444"
      : link.state === "diverted"
        ? "#a855f7"
        : link.state === "warning"
          ? "#f59e0b"
          : link.state === "down"
            ? "#475569"
            : "#10b981";

  const material = useMemo(() => {
    return new THREE.ShaderMaterial({
      vertexShader: FIBER_VERT,
      fragmentShader: FIBER_FRAG,
      transparent: true,
      depthWrite: false,
      uniforms: {
        uTime: { value: 0 },
        uSpeed: { value: isPriority ? 1.45 : 0.45 },
        uColor: { value: new THREE.Color(colorHex) },
        uOpacity: { value: subdued ? .15 : link.state === "down" ? 0.22 : isPriority ? 0.94 : 0.48 },
        uPulseBoost: { value: link.state === "down" ? 0.0 : isPriority ? 1.8 : 0.85 },
      },
    });
  }, [colorHex, isPriority, link.state, subdued]);

  useEffect(() => {
    return () => {
      geometry.dispose();
      material.dispose();
    };
  }, [geometry, material]);

  useFrame(({ clock }) => {
    material.uniforms.uTime.value = clock.getElapsedTime();
  });

  return <mesh geometry={geometry} material={material} />;
}

// Presentation overlay of the active topology link, lifted above the cable tray.
export function StageTrafficRoute({ link }: { link: LinkInfo }) {
  const arrows = useRef<THREE.Group>(null);
  const reduced = useMemo(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches, []);
  const curve = useMemo(() => {
    const [a, , z] = RACK_COORDS[link.source_rack];
    const [b, , endZ] = RACK_COORDS[link.target_rack];
    return new THREE.CatmullRomCurve3([
      new THREE.Vector3(a, 3.27, z),
      new THREE.Vector3(THREE.MathUtils.lerp(a,b,.35), 3.5, z + .26),
      new THREE.Vector3(THREE.MathUtils.lerp(a,b,.72), 3.5, endZ + .26),
      new THREE.Vector3(b, 2.66, endZ),
    ]);
  }, [link.source_rack, link.target_rack]);
  const geometry = useMemo(() => new THREE.TubeGeometry(curve, 40, .039, 8, false), [curve]);
  const up = useMemo(() => new THREE.Vector3(0, 1, 0), []);
  const tangent = useMemo(() => new THREE.Vector3(), []);
  const start = useRef<number | null>(null);
  useEffect(() => () => geometry.dispose(), [geometry]);
  useFrame(({clock}) => {
    const elapsed = clock.getElapsedTime();
    const origin = start.current ??= elapsed;
    arrows.current?.children.forEach((mesh, i) => {
      const t = reduced ? .18 + i * .21 : ((elapsed - origin) * .48 + i / 4) % 1;
      curve.getPointAt(t, mesh.position);
      curve.getTangentAt(t, tangent);
      mesh.quaternion.setFromUnitVectors(up, tangent);
    });
  });
  return <>
    <mesh geometry={geometry} renderOrder={4}>
      <meshBasicMaterial color="#9333ea" depthTest={false} depthWrite={false}/>
    </mesh>
    <group ref={arrows}>
      {[0,1,2,3].map(i => <mesh key={i} renderOrder={5}>
        <coneGeometry args={[.10,.22,8]}/>
        <meshBasicMaterial color="#f3d3ff" depthTest={false} depthWrite={false}/>
      </mesh>)}
    </group>
  </>;
}

const AIRFLOW_FRAG = `
  uniform float uTime;
  uniform vec3 uColor;
  varying vec2 vUv;

  void main() {
    float flow = fract(vUv.x * 3.0 - uTime * 0.85);
    float band = smoothstep(0.05, 0.45, flow) * (1.0 - smoothstep(0.55, 0.95, flow));
    float edgeFade = sin(vUv.y * 3.14159);
    float alpha = (0.18 + band * 0.52) * edgeFade;
    gl_FragColor = vec4(uColor * (0.95 + band * 0.6), alpha);
  }
`;

const PLUME_VERT = `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const PLUME_FRAG = `
  uniform float uTime;
  uniform float uIntensity;
  varying vec2 vUv;

  void main() {
    float xDist = abs(vUv.x - 0.5) * 2.0;
    float horizFade = smoothstep(1.0, 0.12, xDist);
    float vertFade = smoothstep(0.0, 0.25, vUv.y) * smoothstep(1.0, 0.28, vUv.y);
    float ripple = 0.82 + 0.18 * sin(vUv.y * 12.0 - uTime * 2.6 + vUv.x * 5.0);
    vec3 coolCol = vec3(0.95, 0.55, 0.15);
    vec3 hotCol = vec3(0.96, 0.22, 0.16);
    vec3 col = mix(coolCol, hotCol, clamp(uIntensity, 0.0, 1.0));
    float alpha = horizFade * vertFade * ripple * uIntensity * 0.62;
    gl_FragColor = vec4(col, alpha);
  }
`;

function ColdAirStreamline({ points }: { points: [number, number, number][] }) {
  const geometry = useMemo(() => {
    const curve = new THREE.CatmullRomCurve3(
      points.map((p) => new THREE.Vector3(p[0], p[1], p[2]))
    );
    return new THREE.TubeGeometry(curve, 32, 0.045, 8, false);
  }, [points]);

  const material = useMemo(() => {
    return new THREE.ShaderMaterial({
      vertexShader: FIBER_VERT,
      fragmentShader: AIRFLOW_FRAG,
      transparent: true,
      depthWrite: false,
      uniforms: {
        uTime: { value: 0 },
        uColor: { value: new THREE.Color("#38bdf8") },
      },
    });
  }, []);

  useEffect(() => {
    return () => {
      geometry.dispose();
      material.dispose();
    };
  }, [geometry, material]);

  useFrame(({ clock }) => {
    material.uniforms.uTime.value = clock.getElapsedTime();
  });

  return <mesh geometry={geometry} material={material} />;
}

function RackThermalPlume({ rack }: { rack: RackInfo }) {
  const pos = RACK_COORDS[rack.id] || [0, 0, 0];
  const intensity = Math.max(0, Math.min(1, (rack.temp_out_c - 32.3) / 2.2));

  const material = useMemo(() => {
    return new THREE.ShaderMaterial({
      vertexShader: PLUME_VERT,
      fragmentShader: PLUME_FRAG,
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending,
      uniforms: {
        uTime: { value: 0 },
        uIntensity: { value: intensity },
      },
    });
  }, []);

  useEffect(() => {
    material.uniforms.uIntensity.value = intensity;
  }, [intensity, material]);

  useEffect(() => {
    return () => material.dispose();
  }, [material]);

  useFrame(({ clock }) => {
    material.uniforms.uTime.value = clock.getElapsedTime();
  });

  if (intensity < 0.06) return null;

  const rearOffsetZ = pos[2] > 0 ? 0.55 : -0.55;

  return (
    <group position={[pos[0], 2.55, pos[2] + rearOffsetZ]}>
      <mesh material={material}>
        <planeGeometry args={[1.05, 1.55]} />
      </mesh>
      <mesh material={material} rotation={[0, Math.PI / 2, 0]}>
        <planeGeometry args={[0.95, 1.55]} />
      </mesh>
    </group>
  );
}

export function ThermalCFDOverlay({
  racks,
  viewMode,
  isFirstPerson,
}: {
  racks: RackInfo[];
  viewMode: ViewMode;
  isFirstPerson: boolean;
}) {
  if (viewMode !== "thermal") return null;

  return (
    <group>
      {/* Underfloor plenum -> Perforated tile -> Rack cold intake streamlines */}
      {[-2.28, -0.76, 0.76, 2.28].map((rx) => (
        <group key={`cf-${rx}`}>
          {/* Supply to Central Cold Aisle (Row B intake) */}
          <ColdAirStreamline
            points={[
              [-6.35, -0.22, 0.0],
              [rx * 0.65, -0.22, -0.25],
              [rx, -0.18, -0.68],
              [rx, 0.35, -0.78],
              [rx, 1.1, -1.42],
            ]}
          />
          {/* Supply to Central Cold Aisle (Row A intake, facing -Z) */}
          <ColdAirStreamline
            points={[
              [-6.35, -0.22, 0.0],
              [rx * 0.65, -0.22, 0.25],
              [rx, -0.18, 0.68],
              [rx, 0.35, 0.78],
              [rx, 1.1, 1.42],
            ]}
          />
        </group>
      ))}

      {/* Volumetric Rising Thermal Exhaust Plumes */}
      {racks.map((rack) => (
        <RackThermalPlume key={`plume-${rack.id}`} rack={rack} />
      ))}

      {/* Minimal CRAC Badges */}
      {!isFirstPerson && (
        <>
          <Html position={[-6.85, 2.95, 0.0]} center zIndexRange={[4, 0]}>
            <div className="pointer-events-none select-none whitespace-nowrap rounded border border-sky-400/50 bg-slate-900/90 px-2 py-0.5 font-mono text-[10px] font-semibold text-sky-200 shadow">
              CRAC-01
            </div>
          </Html>
          <Html position={[4.55, 2.95, -5.1]} center zIndexRange={[4, 0]}>
            <div className="pointer-events-none select-none whitespace-nowrap rounded border border-sky-400/50 bg-slate-900/90 px-2 py-0.5 font-mono text-[10px] font-semibold text-sky-200 shadow">
              CRAC-02
            </div>
          </Html>
        </>
      )}
    </group>
  );
}
