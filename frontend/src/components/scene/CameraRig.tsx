import { useEffect, useRef } from "react";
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
  cameraMode: CameraMode;
  focusedRack: string | null;
  overviewPreset: OverviewPreset;
  presetTrigger: number;
  fpWaypoint: FpWaypointKey;
  fpWaypointTrigger: number;
  onPointerLockChange?: (locked: boolean) => void;
  onCanvasReady?: (canvas: HTMLCanvasElement) => void;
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
    if (cameraMode !== "overview") return;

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
  }, [cameraMode, focusedRack, overviewPreset, presetTrigger]);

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
      minDistance={2.2}
      maxDistance={34}
      onStart={() => {
        ovAnimating.current = false;
      }}
    />
  );
}
