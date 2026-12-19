import { useEffect, useLayoutEffect, useRef } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import {
  COLLIDER_BOXES,
  FP_WAYPOINTS,
  RACK_COORDS,
  ROOM_WALK_BOUNDS,
  type CameraMode,
  type FpWaypointKey,
  type OverviewPreset,
} from "./constants";

interface Props {
  stageLocked?: boolean;
  stagePhase?: number;
  stagePair?: string | null;
  recenter?: number;
  cameraMode: CameraMode;
  focusedRack: string | null;
  overviewPreset: OverviewPreset;
  presetTrigger: number;
  fpWaypoint: FpWaypointKey;
  fpWaypointTrigger: number;
  onPointerLockChange?: (locked: boolean) => void;
  onCanvasReady?: (canvas: HTMLCanvasElement) => void;
}

// Start on the aisle side of row A so the first approach doesn't need a U-turn.
function stagePose(rack: string | null, phase: number, pair: string | null) {
  const coords = rack && RACK_COORDS[rack];
  if (!coords) return {
    position: new THREE.Vector3(7.6, 5.25, -5.7),
    target: new THREE.Vector3(0, 1.05, 0),
  };
  const [x, , z] = coords;
  const side = z > 0 ? -1 : 1;
  const height = rack === "Rack-B1" || rack === "Rack-B2" ? 1.63 : 1.24;
  const destination = pair ? RACK_COORDS[pair] : undefined;
  if (destination) {
    const [dx, , dz] = destination;
    return {
      position: new THREE.Vector3(5.45, phase === 4 ? 6.0 : 5.05, .92),
      target: new THREE.Vector3(dx * .62, phase === 4 ? 1.62 : 2.15, dz * .69),
    };
  }
  if (phase === 0 || phase === 4) {
    return {
      position: phase === 0
        ? new THREE.Vector3(6.2, 4.5, side * 3.4)
        : new THREE.Vector3(5.9, 5.3, side * 3.9),
      target: new THREE.Vector3(x * (phase === 4 ? .55 : .8), 1.15, z * .72),
    };
  }
  if (phase === 2) {
    if (rack === "Rack-B2") {
      return {
        position: new THREE.Vector3(x + .60, 2.30, z + 3.18),
        target: new THREE.Vector3(x + .25, 1.81, z + .5),
      };
    }
    return {
      position: new THREE.Vector3(x + 1.6, 1.87, z + side * 2.98),
      target: new THREE.Vector3(x + side * .30, height, z + side * .5),
    };
  }
  return {
    position: phase === 3
      ? new THREE.Vector3(x - .85, height + .40, z + side * 2.64)
      : new THREE.Vector3(x + .4, height + .16, z + side * 3.22),
    target: new THREE.Vector3(x, height, z + side * .5),
  };
}

function stageMove(camera: THREE.Camera, rack: string | null, phase: number, pair: string | null) {
  const from = camera.position.clone();
  const { position: to, target } = stagePose(rack, phase, pair);
  const distance = from.distanceTo(to);
  const a = from.clone().lerp(to, .33);
  const b = from.clone().lerp(to, .67);
  // Descend outside the racks, then enter through the middle of the aisle doors.
  const outside = from.y > 3 || to.y > 3;
  if ((from.y > 3) !== (to.y > 3)) {
    const entering = from.y > to.y;
    const far = entering ? a : b;
    const near = entering ? b : a;
    const blend = THREE.MathUtils.smoothstep(distance, 3, 8);
    far.lerp(new THREE.Vector3(7.2, 2.05, .85), blend);
    near.lerp(new THREE.Vector3(3.4, 1.48, .3), blend);
  }
  const path = new THREE.CubicBezierCurve3(from, a, b, to);
  const start = camera.getWorldDirection(new THREE.Vector3());
  const initialAim = start.clone().multiplyScalar(Math.max(2.7, from.length())).add(from);
  const end = target.clone().sub(to).normalize();
  const yaw = Math.atan2(start.x, start.z);
  const turn = Math.atan2(end.x, end.z) - yaw;
  const shortest = Math.atan2(Math.sin(turn), Math.cos(turn));
  const pitch = Math.asin(start.y);
  const rise = Math.asin(end.y) - pitch;
  const aim = new THREE.Vector3();
  const duration = Math.min(1.18, .34 + distance * .081 + Math.abs(shortest) * .164);
  let elapsed = 0;
  return (delta: number, orbitTarget: THREE.Vector3) => {
    // Bound long frames so a shader compile or a hidden tab doesn't skip the move.
    elapsed += Math.min(delta, .08);
    const t = Math.min(1, elapsed / duration);
    const u = t * t * (3 - 2 * t);
    path.getPoint(u, camera.position);
    if (outside) {
      // Keep the rack in view during a dolly, even when the camera is close.
      aim.copy(initialAim).lerp(target, u);
    } else {
      // Turning between opposite rows: interpolate heading, never roll the horizon.
      aim.setFromSphericalCoords(1, Math.PI / 2 - pitch - rise * u, yaw + shortest * u);
      aim.add(camera.position);
    }
    // Keep orbit controls on the same sight line during a manual takeover.
    const radius = THREE.MathUtils.lerp(Math.max(2.7, from.length()), to.distanceTo(target), u);
    orbitTarget.copy(aim).sub(camera.position).setLength(radius).add(camera.position);
    camera.lookAt(aim);
    camera.updateMatrixWorld();
    return t === 1;
  };
}

function resolveCollision(nx: number, nz: number, ox: number, oz: number): [number, number] {
  const x = THREE.MathUtils.clamp(nx, ROOM_WALK_BOUNDS.minX, ROOM_WALK_BOUNDS.maxX);
  const z = THREE.MathUtils.clamp(nz, ROOM_WALK_BOUNDS.minZ, ROOM_WALK_BOUNDS.maxZ);

  const hits = (px: number, pz: number) =>
    COLLIDER_BOXES.some(
      (b) => px >= b.minX && px <= b.maxX && pz >= b.minZ && pz <= b.maxZ
    );

  if (!hits(x, z)) return [x, z];
  if (!hits(x, oz)) return [x, oz];
  if (!hits(ox, z)) return [ox, z];
  return [ox, oz];
}

function computeYawPitch(from: THREE.Vector3, to: THREE.Vector3): [number, number] {
  const dir = new THREE.Vector3().subVectors(to, from).normalize();
  const yaw = Math.atan2(-dir.x, -dir.z);
  const pitch = Math.asin(THREE.MathUtils.clamp(dir.y, -0.95, 0.95));
  return [yaw, pitch];
}

function requestLockSafe(dom: HTMLCanvasElement | null) {
  if (!dom || document.pointerLockElement === dom) return;
  try {
    const maybePromise = dom.requestPointerLock?.() as unknown as Promise<void> | undefined;
    if (maybePromise && typeof maybePromise.catch === "function") {
      maybePromise.catch(() => {});
    }
  } catch {
    // ignore browser gesture / sandbox rejections
  }
}

function exitLockSafe() {
  if (document.pointerLockElement) {
    try {
      document.exitPointerLock?.();
    } catch {
      // ignore
    }
  }
}

export function CameraRig({
  stageLocked = false,
  stagePhase = -1,
  stagePair = null,
  recenter = 0,
  cameraMode,
  focusedRack,
  overviewPreset,
  presetTrigger,
  fpWaypoint,
  fpWaypointTrigger,
  onPointerLockChange,
  onCanvasReady,
}: Props) {
  const { camera, gl } = useThree();
  const controlsRef = useRef<any>(null);
  const move = useRef<ReturnType<typeof stageMove> | null>(null);
  const staged = useRef(false);

  useLayoutEffect(() => {
    move.current = null;
    if (stageLocked) {
      if (!staged.current || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        const { position, target } = stagePose(focusedRack, stagePhase, stagePair);
        controlsRef.current?.target.copy(target);
        camera.position.copy(position);
        camera.lookAt(target);
        camera.updateMatrixWorld();
      } else {
        move.current = stageMove(camera, focusedRack, stagePhase, stagePair);
      }
    }
    staged.current = stageLocked;
  }, [camera, stageLocked, focusedRack, stagePhase, stagePair, recenter]);

  // Overview state
  const ovTargetPos = useRef(new THREE.Vector3(8.8, 6.4, 9.2));
  const ovTargetLook = useRef(new THREE.Vector3(0, 0.85, 0));
  const ovAnimating = useRef(false);

  // First-Person state
  const fpTargetPos = useRef(new THREE.Vector3(...FP_WAYPOINTS.entry.pos));
  const fpTargetYaw = useRef(0);
  const fpTargetPitch = useRef(0);
  const fpYaw = useRef(0);
  const fpPitch = useRef(0);
  const fpAnimating = useRef(false);

  const keysRef = useRef<Set<string>>(new Set());
  const isLockedRef = useRef(false);
  const isDraggingRef = useRef(false);
  const lastPointerRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });
  const wheelVelRef = useRef(0);
  const eulerRef = useRef(new THREE.Euler(0, 0, 0, "YXZ"));

  // Expose canvas DOM element to parent for user-gesture pointer lock
  useEffect(() => {
    onCanvasReady?.(gl.domElement);
  }, [gl, onCanvasReady]);

  // Dynamic FOV switch & auto-release pointer lock when leaving First-Person
  useEffect(() => {
    if (camera instanceof THREE.PerspectiveCamera) {
      camera.fov = cameraMode === "firstPerson" ? 58 : 38;
      camera.updateProjectionMatrix();
    }
    if (cameraMode !== "firstPerson") {
      exitLockSafe();
      isLockedRef.current = false;
      onPointerLockChange?.(false);
    }
  }, [camera, cameraMode, onPointerLockChange]);

  // Overview camera transitions
  useEffect(() => {
    if (stageLocked || cameraMode !== "overview") return;

    if (focusedRack && RACK_COORDS[focusedRack]) {
      const [rx, , rz] = RACK_COORDS[focusedRack];
      if (rz < 0) {
        ovTargetPos.current.set(rx + 4.8, 5.0, 5.2);
        ovTargetLook.current.set(rx * 0.7, 1.25, -0.6);
      } else {
        ovTargetPos.current.set(rx + 4.4, 4.6, rz + 5.4);
        ovTargetLook.current.set(rx * 0.65, 1.25, rz * 0.45);
      }
    } else if (overviewPreset === "top") {
      ovTargetPos.current.set(0.01, 14.8, 0.4);
      ovTargetLook.current.set(0, 0.8, 0);
    } else if (overviewPreset === "front") {
      ovTargetPos.current.set(0, 3.2, 11.4);
      ovTargetLook.current.set(0, 1.1, 0);
    } else {
      ovTargetPos.current.set(8.8, 6.4, 9.2);
      ovTargetLook.current.set(0, 0.85, 0);
    }
    ovAnimating.current = true;
  }, [cameraMode, focusedRack, overviewPreset, presetTrigger, stageLocked]);

  // First-Person waypoint or focusedRack transition
  useEffect(() => {
    if (cameraMode !== "firstPerson") return;

    let posArr: [number, number, number];
    let lookArr: [number, number, number];

    if (focusedRack && RACK_COORDS[focusedRack]) {
      const [rx, , rz] = RACK_COORDS[focusedRack];
      posArr = rz > 0 ? [rx + 0.55, 1.55, rz - 1.95] : [rx + 0.55, 1.55, rz + 1.95];
      lookArr = [rx, 1.22, rz];
    } else {
      const wp = FP_WAYPOINTS[fpWaypoint];
      posArr = wp.pos;
      lookArr = wp.lookAt;
    }

    const from = new THREE.Vector3(...posArr);
    const to = new THREE.Vector3(...lookArr);
    const [y, p] = computeYawPitch(from, to);

    fpTargetPos.current.copy(from);
    fpTargetYaw.current = y;
    fpTargetPitch.current = p;
    fpAnimating.current = true;
  }, [cameraMode, focusedRack, fpWaypoint, fpWaypointTrigger]);

  // Keyboard, Pointer Lock ('M' toggle), damped trackpad/wheel & drag fallback
  useEffect(() => {
    if (cameraMode !== "firstPerson") return;

    const dom = gl.domElement;

    const onPointerLockChangeEvent = () => {
      const locked = document.pointerLockElement === dom;
      isLockedRef.current = locked;
      if (locked) {
        isDraggingRef.current = false;
      }
      onPointerLockChange?.(locked);
    };

    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.code === "KeyM") {
        e.preventDefault();
        if (isLockedRef.current) {
          exitLockSafe();
        } else {
          requestLockSafe(dom);
        }
        return;
      }
      keysRef.current.add(e.code);
    };

    const onKeyUp = (e: KeyboardEvent) => {
      keysRef.current.delete(e.code);
    };

    const onMouseMove = (e: MouseEvent) => {
      if (!isLockedRef.current) return;
      const dx = e.movementX || 0;
      const dy = e.movementY || 0;
      // Ignore occasional browser pointer-lock warp spikes
      if (Math.abs(dx) > 250 || Math.abs(dy) > 250) return;
      if (Math.abs(dx) + Math.abs(dy) > 0) {
        fpAnimating.current = false;
      }
      fpYaw.current -= dx * 0.0024;
      fpPitch.current = THREE.MathUtils.clamp(
        fpPitch.current - dy * 0.0022,
        -0.72,
        0.72
      );
    };

    const onPointerDown = (e: PointerEvent) => {
      if (isLockedRef.current || e.button !== 0) return;
      isDraggingRef.current = true;
      lastPointerRef.current = { x: e.clientX, y: e.clientY };
    };

    const onPointerMove = (e: PointerEvent) => {
      if (isLockedRef.current || !isDraggingRef.current) return;
      const dx = e.clientX - lastPointerRef.current.x;
      const dy = e.clientY - lastPointerRef.current.y;
      lastPointerRef.current = { x: e.clientX, y: e.clientY };
      if (Math.abs(dx) + Math.abs(dy) > 1) {
        fpAnimating.current = false;
      }
      fpYaw.current -= dx * 0.0038;
      fpPitch.current = THREE.MathUtils.clamp(
        fpPitch.current - dy * 0.0032,
        -0.72,
        0.72
      );
    };

    const onPointerUp = () => {
      isDraggingRef.current = false;
    };

    // Normalized, velocity-damped trackpad/wheel walking (prevents trackpad rocket speed)
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const raw =
        e.deltaMode === 1
          ? e.deltaY * 16
          : e.deltaMode === 2
            ? e.deltaY * 120
            : e.deltaY;
      const clamped = THREE.MathUtils.clamp(raw, -80, 80);
      if (Math.abs(clamped) > 1) {
        fpAnimating.current = false;
      }
      wheelVelRef.current = THREE.MathUtils.clamp(
        wheelVelRef.current - clamped * 0.018,
        -2.4,
        2.4
      );
    };

    document.addEventListener("pointerlockchange", onPointerLockChangeEvent);
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    window.addEventListener("mousemove", onMouseMove);
    dom.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
    dom.addEventListener("wheel", onWheel, { passive: false });

    return () => {
      keysRef.current.clear();
      isDraggingRef.current = false;
      wheelVelRef.current = 0;
      document.removeEventListener("pointerlockchange", onPointerLockChangeEvent);
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      window.removeEventListener("mousemove", onMouseMove);
      dom.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
      dom.removeEventListener("wheel", onWheel);
    };
  }, [cameraMode, camera, gl, onPointerLockChange]);

  useFrame((_, delta) => {
    if (stageLocked) {
      const orbit = controlsRef.current;
      if (orbit && move.current?.(delta, orbit.target)) move.current = null;
      return;
    }
    if (cameraMode === "overview") {
      if (!ovAnimating.current) return;
      const step = Math.min(1, delta * 4.8);
      camera.position.lerp(ovTargetPos.current, step);
      if (controlsRef.current) {
        controlsRef.current.target.lerp(ovTargetLook.current, step);
        controlsRef.current.update();
      }
      const camDist = camera.position.distanceTo(ovTargetPos.current);
      const lookDist = controlsRef.current
        ? controlsRef.current.target.distanceTo(ovTargetLook.current)
        : 0;
      if (camDist < 0.05 && lookDist < 0.05) {
        ovAnimating.current = false;
      }
      return;
    }

    // First-Person mode frame update: WASD + damped trackpad/wheel velocity
    const keys = keysRef.current;
    let moveFwd = 0;
    let moveRight = 0;
    if (keys.has("KeyW") || keys.has("ArrowUp")) moveFwd += 1;
    if (keys.has("KeyS") || keys.has("ArrowDown")) moveFwd -= 1;
    if (keys.has("KeyD") || keys.has("ArrowRight")) moveRight += 1;
    if (keys.has("KeyA") || keys.has("ArrowLeft")) moveRight -= 1;

    const hasWheelVel = Math.abs(wheelVelRef.current) > 0.01;

    if (moveFwd !== 0 || moveRight !== 0 || hasWheelVel) {
      fpAnimating.current = false;
      const speed = keys.has("ShiftLeft") || keys.has("ShiftRight") ? 4.2 : 2.6;
      const len = Math.hypot(moveFwd, moveRight) || 1;
      const nf = moveFwd !== 0 ? moveFwd / len : 0;
      const nr = moveRight !== 0 ? moveRight / len : 0;

      const sinY = Math.sin(fpYaw.current);
      const cosY = Math.cos(fpYaw.current);

      const dx = (-sinY * nf * speed + cosY * nr * speed - sinY * wheelVelRef.current) * delta;
      const dz = (-cosY * nf * speed - sinY * nr * speed - cosY * wheelVelRef.current) * delta;

      const [nx, nz] = resolveCollision(
        camera.position.x + dx,
        camera.position.z + dz,
        camera.position.x,
        camera.position.z
      );
      camera.position.set(
        nx,
        THREE.MathUtils.lerp(camera.position.y, 1.62, Math.min(1, delta * 6)),
        nz
      );

      wheelVelRef.current *= Math.exp(-10 * delta);
      if (Math.abs(wheelVelRef.current) <= 0.01) wheelVelRef.current = 0;
    } else if (fpAnimating.current) {
      const step = Math.min(1, delta * 5.2);
      camera.position.lerp(fpTargetPos.current, step);

      let diffYaw = fpTargetYaw.current - fpYaw.current;
      while (diffYaw > Math.PI) diffYaw -= Math.PI * 2;
      while (diffYaw < -Math.PI) diffYaw += Math.PI * 2;
      fpYaw.current += diffYaw * step;
      fpPitch.current = THREE.MathUtils.lerp(fpPitch.current, fpTargetPitch.current, step);

      if (
        camera.position.distanceTo(fpTargetPos.current) < 0.04 &&
        Math.abs(diffYaw) < 0.02
      ) {
        fpAnimating.current = false;
      }
    }

    eulerRef.current.set(fpPitch.current, fpYaw.current, 0, "YXZ");
    camera.quaternion.setFromEuler(eulerRef.current);
  });

  if (cameraMode === "firstPerson") return null;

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
      minDistance={stageLocked ? .85 : 2.2}
      maxDistance={34}
      onStart={() => {
        move.current = null;
        ovAnimating.current = false;
      }}
    />
  );
}
