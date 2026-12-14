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
}

function resolveCollision(nx: number, nz: number, ox: number, oz: number): [number, number] {
  let x = THREE.MathUtils.clamp(nx, ROOM_WALK_BOUNDS.minX, ROOM_WALK_BOUNDS.maxX);
  let z = THREE.MathUtils.clamp(nz, ROOM_WALK_BOUNDS.minZ, ROOM_WALK_BOUNDS.maxZ);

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

export function CameraRig({
  cameraMode,
  focusedRack,
  overviewPreset,
  presetTrigger,
  fpWaypoint,
  fpWaypointTrigger,
}: Props) {
  const { camera, gl } = useThree();
  const controlsRef = useRef<any>(null);

  // Overview state
  const ovTargetPos = useRef(new THREE.Vector3(11.6, 8.8, 12.0));
  const ovTargetLook = useRef(new THREE.Vector3(0, 1.0, 0));
  const ovAnimating = useRef(false);

  // First-Person state
  const fpTargetPos = useRef(new THREE.Vector3(...FP_WAYPOINTS.entry.pos));
  const fpTargetYaw = useRef(0);
  const fpTargetPitch = useRef(0);
  const fpYaw = useRef(0);
  const fpPitch = useRef(0);
  const fpAnimating = useRef(false);

  const keysRef = useRef<Set<string>>(new Set());
  const isDraggingRef = useRef(false);
  const lastPointerRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });
  const eulerRef = useRef(new THREE.Euler(0, 0, 0, "YXZ"));

  // Dynamic FOV switch: 34° architectural isometric vs 58° immersive first-person
  useEffect(() => {
    if (camera instanceof THREE.PerspectiveCamera) {
      camera.fov = cameraMode === "firstPerson" ? 58 : 34;
      camera.updateProjectionMatrix();
    }
  }, [camera, cameraMode]);

  // Overview camera transitions
  useEffect(() => {
    if (cameraMode !== "overview") return;

    if (focusedRack && RACK_COORDS[focusedRack]) {
      const [rx, , rz] = RACK_COORDS[focusedRack];
      ovTargetPos.current.set(rx + 1.05, 1.48, rz + 2.35);
      ovTargetLook.current.set(rx, 1.18, rz);
    } else if (overviewPreset === "top") {
      ovTargetPos.current.set(0.01, 18.2, 0.5);
      ovTargetLook.current.set(0, 0.8, 0);
    } else if (overviewPreset === "front") {
      ovTargetPos.current.set(0, 3.6, 14.5);
      ovTargetLook.current.set(0, 1.2, 0);
    } else {
      ovTargetPos.current.set(11.6, 8.8, 12.0);
      ovTargetLook.current.set(0, 1.0, 0);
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
      posArr = [rx + 0.55, 1.48, rz + 1.85];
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

  // Keyboard & mouse-drag look listeners for First-Person mode
  useEffect(() => {
    if (cameraMode !== "firstPerson") return;

    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      keysRef.current.add(e.code);
    };
    const onKeyUp = (e: KeyboardEvent) => {
      keysRef.current.delete(e.code);
    };

    const dom = gl.domElement;
    const onPointerDown = (e: PointerEvent) => {
      if (e.button !== 0) return;
      isDraggingRef.current = true;
      lastPointerRef.current = { x: e.clientX, y: e.clientY };
    };
    const onPointerMove = (e: PointerEvent) => {
      if (!isDraggingRef.current) return;
      const dx = e.clientX - lastPointerRef.current.x;
      const dy = e.clientY - lastPointerRef.current.y;
      lastPointerRef.current = { x: e.clientX, y: e.clientY };
      if (Math.abs(dx) + Math.abs(dy) > 1) {
        fpAnimating.current = false;
      }
      fpYaw.current -= dx * 0.0042;
      fpPitch.current = THREE.MathUtils.clamp(
        fpPitch.current - dy * 0.0036,
        -0.65,
        0.65
      );
    };
    const onPointerUp = () => {
      isDraggingRef.current = false;
    };
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      fpAnimating.current = false;
      const step = -Math.sign(e.deltaY) * 0.45;
      const fwdX = -Math.sin(fpYaw.current);
      const fwdZ = -Math.cos(fpYaw.current);
      const [nx, nz] = resolveCollision(
        camera.position.x + fwdX * step,
        camera.position.z + fwdZ * step,
        camera.position.x,
        camera.position.z
      );
      camera.position.set(nx, camera.position.y, nz);
    };

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    dom.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
    dom.addEventListener("wheel", onWheel, { passive: false });

    return () => {
      keysRef.current.clear();
      isDraggingRef.current = false;
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      dom.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
      dom.removeEventListener("wheel", onWheel);
    };
  }, [cameraMode, camera, gl]);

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

    // First-Person mode frame update
    const keys = keysRef.current;
    let moveFwd = 0;
    let moveRight = 0;
    if (keys.has("KeyW") || keys.has("ArrowUp")) moveFwd += 1;
    if (keys.has("KeyS") || keys.has("ArrowDown")) moveFwd -= 1;
    if (keys.has("KeyD") || keys.has("ArrowRight")) moveRight += 1;
    if (keys.has("KeyA") || keys.has("ArrowLeft")) moveRight -= 1;

    if (moveFwd !== 0 || moveRight !== 0) {
      fpAnimating.current = false;
      const speed = keys.has("ShiftLeft") || keys.has("ShiftRight") ? 4.2 : 2.6;
      const len = Math.hypot(moveFwd, moveRight);
      const nf = moveFwd / len;
      const nr = moveRight / len;

      const sinY = Math.sin(fpYaw.current);
      const cosY = Math.cos(fpYaw.current);
      const dx = (-sinY * nf + cosY * nr) * speed * delta;
      const dz = (-cosY * nf - sinY * nr) * speed * delta;

      const [nx, nz] = resolveCollision(
        camera.position.x + dx,
        camera.position.z + dz,
        camera.position.x,
        camera.position.z
      );
      camera.position.set(nx, THREE.MathUtils.lerp(camera.position.y, 1.62, Math.min(1, delta * 6)), nz);
    } else if (fpAnimating.current) {
      const step = Math.min(1, delta * 5.2);
      camera.position.lerp(fpTargetPos.current, step);

      // Shortest-angle yaw lerp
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
