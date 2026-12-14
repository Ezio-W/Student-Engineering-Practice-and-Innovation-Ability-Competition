export const RACK_W = 1.08;
export const RACK_H = 2.26;
export const RACK_D = 1.18;
export const RACK_FEET_H = 0.04;

export const RACK_COORDS: Record<string, [number, number, number]> = {
  "Rack-A1": [-2.28, 0, 2.10],
  "Rack-A2": [-0.76, 0, 2.10],
  "Rack-A3": [0.76, 0, 2.10],
  "Rack-A4": [2.28, 0, 2.10],
  "Rack-B1": [-2.28, 0, -2.10],
  "Rack-B2": [-0.76, 0, -2.10],
  "Rack-B3": [0.76, 0, -2.10],
  "Rack-B4": [2.28, 0, -2.10],
};

export const ROOM_FLOOR_W = 16.0;
export const ROOM_FLOOR_D = 12.0;

export const ROOM_WALK_BOUNDS = {
  minX: -7.35,
  maxX: 7.35,
  minZ: -5.35,
  maxZ: 5.35,
};

export interface AABB2D {
  minX: number;
  maxX: number;
  minZ: number;
  maxZ: number;
}

const PAD = 0.34;
export const COLLIDER_BOXES: AABB2D[] = [
  ...Object.values(RACK_COORDS).map(([rx, , rz]) => ({
    minX: rx - RACK_W / 2 - PAD,
    maxX: rx + RACK_W / 2 + PAD,
    minZ: rz - RACK_D / 2 - PAD,
    maxZ: rz + RACK_D / 2 + PAD,
  })),
  // CRAC-01 at [-6.85, 0, 0.0] (rotated +X: X depth 0.92, Z width 1.65)
  { minX: -6.85 - 0.46 - PAD, maxX: -6.85 + 0.46 + PAD, minZ: -0.825 - PAD, maxZ: 0.825 + PAD },
  // CRAC-02 at [4.55, 0, -5.10] (facing +Z: X width 1.65, Z depth 0.92)
  { minX: 4.55 - 0.825 - PAD, maxX: 4.55 + 0.825 + PAD, minZ: -5.10 - 0.46 - PAD, maxZ: -5.10 + 0.46 + PAD },
  // PDU-01 at [6.35, 0, -5.10] (facing +Z: X width 0.96, Z depth 0.86)
  { minX: 6.35 - 0.48 - PAD, maxX: 6.35 + 0.48 + PAD, minZ: -5.10 - 0.43 - PAD, maxZ: -5.10 + 0.43 + PAD },
];

export type CameraMode = "overview" | "firstPerson";
export type OverviewPreset = "iso" | "top" | "front";
export type FpWaypointKey = "entry" | "aisle" | "rackA2" | "crac";

export interface FpWaypoint {
  pos: [number, number, number];
  lookAt: [number, number, number];
}

export const FP_WAYPOINTS: Record<FpWaypointKey, FpWaypoint> = {
  entry: {
    pos: [5.4, 1.62, 0.0],
    lookAt: [-1.5, 1.28, 0.0],
  },
  aisle: {
    pos: [2.35, 1.60, 0.0],
    lookAt: [-2.4, 1.25, -0.35],
  },
  rackA2: {
    pos: [-0.20, 1.48, 4.35],
    lookAt: [-0.76, 1.22, 2.10],
  },
  crac: {
    pos: [-4.25, 1.55, 0.85],
    lookAt: [-6.85, 1.32, 0.0],
  },
};
