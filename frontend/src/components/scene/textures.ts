import * as THREE from "three";

interface FloorTexBundle {
  map: THREE.CanvasTexture;
  bumpMap: THREE.CanvasTexture;
  roughnessMap: THREE.CanvasTexture;
}

interface PerforatedTexBundle {
  map: THREE.CanvasTexture;
  bumpMap: THREE.CanvasTexture;
}

interface HexMeshTexBundle {
  alphaMap: THREE.CanvasTexture;
  bumpMap: THREE.CanvasTexture;
}

let cachedFloor: FloorTexBundle | null = null;
let cachedPerforated: PerforatedTexBundle | null = null;
let cachedHexMesh: HexMeshTexBundle | null = null;
let cachedSteelRough: THREE.CanvasTexture | null = null;
let cachedCeiling: THREE.CanvasTexture | null = null;
let cachedCracHmi: THREE.CanvasTexture | null = null;
const switchFaceCache = new Map<string, THREE.CanvasTexture>();
const serverFaceCache = new Map<string, THREE.CanvasTexture>();

export function getFloorTileTextures(): FloorTexBundle {
  if (cachedFloor) return cachedFloor;

  const size = 512;
  const colCanvas = document.createElement("canvas");
  colCanvas.width = size;
  colCanvas.height = size;
  const colCtx = colCanvas.getContext("2d")!;

  const bumpCanvas = document.createElement("canvas");
  bumpCanvas.width = size;
  bumpCanvas.height = size;
  const bumpCtx = bumpCanvas.getContext("2d")!;

  const roughCanvas = document.createElement("canvas");
  roughCanvas.width = size;
  roughCanvas.height = size;
  const roughCtx = roughCanvas.getContext("2d")!;

  // Base anti-static light grey tile
  colCtx.fillStyle = "#d8dee6";
  colCtx.fillRect(0, 0, size, size);

  bumpCtx.fillStyle = "#e0e0e0";
  bumpCtx.fillRect(0, 0, size, size);

  roughCtx.fillStyle = "#8c8c8c";
  roughCtx.fillRect(0, 0, size, size);

  // Subtle terrazzo industrial micro-speckle (deterministic PRNG)
  let seed = 4219;
  const rand = () => {
    seed = (seed * 16807) % 2147483647;
    return (seed - 1) / 2147483646;
  };
  for (let i = 0; i < 2200; i++) {
    const x = rand() * size;
    const y = rand() * size;
    const r = 0.8 + rand() * 1.4;
    colCtx.fillStyle = rand() > 0.5 ? "rgba(180,190,202,0.45)" : "rgba(240,244,248,0.5)";
    colCtx.fillRect(x, y, r, r);
    roughCtx.fillStyle = rand() > 0.5 ? "#7a7a7a" : "#9c9c9c";
    roughCtx.fillRect(x, y, r, r);
  }

  // Crisp beveled tile seams (2x2 tiles per texture unit)
  const drawSeam = (ctx: CanvasRenderingContext2D, color: string, w: number) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = w;
    for (const p of [0, size / 2, size]) {
      ctx.beginPath();
      ctx.moveTo(p, 0);
      ctx.lineTo(p, size);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, p);
      ctx.lineTo(size, p);
      ctx.stroke();
    }
  };
  drawSeam(colCtx, "#9aa5b4", 4);
  drawSeam(bumpCtx, "#383838", 5);
  drawSeam(roughCtx, "#d0d0d0", 4);

  const mkTex = (canvas: HTMLCanvasElement, isColor: boolean) => {
    const t = new THREE.CanvasTexture(canvas);
    t.wrapS = THREE.RepeatWrapping;
    t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(13.3, 10.0);
    t.anisotropy = 8;
    if (isColor) t.colorSpace = THREE.SRGBColorSpace;
    t.needsUpdate = true;
    return t;
  };

  cachedFloor = {
    map: mkTex(colCanvas, true),
    bumpMap: mkTex(bumpCanvas, false),
    roughnessMap: mkTex(roughCanvas, false),
  };
  return cachedFloor;
}

export function getPerforatedTileTextures(): PerforatedTexBundle {
  if (cachedPerforated) return cachedPerforated;

  const size = 256;
  const colCanvas = document.createElement("canvas");
  colCanvas.width = size;
  colCanvas.height = size;
  const colCtx = colCanvas.getContext("2d")!;

  const bumpCanvas = document.createElement("canvas");
  bumpCanvas.width = size;
  bumpCanvas.height = size;
  const bumpCtx = bumpCanvas.getContext("2d")!;

  colCtx.fillStyle = "#c8d0da";
  colCtx.fillRect(0, 0, size, size);
  colCtx.strokeStyle = "#8a95a3";
  colCtx.lineWidth = 10;
  colCtx.strokeRect(5, 5, size - 10, size - 10);

  bumpCtx.fillStyle = "#d8d8d8";
  bumpCtx.fillRect(0, 0, size, size);

  // Crisp ventilation perforations
  const pad = 22;
  const cols = 12;
  const step = (size - pad * 2) / cols;
  for (let gx = 0; gx < cols; gx++) {
    for (let gy = 0; gy < cols; gy++) {
      const px = pad + gx * step + step * 0.18;
      const py = pad + gy * step + step * 0.18;
      const pw = step * 0.64;
      colCtx.fillStyle = "#1e2734";
      colCtx.fillRect(px, py, pw, pw);
      bumpCtx.fillStyle = "#151515";
      bumpCtx.fillRect(px, py, pw, pw);
    }
  }

  const map = new THREE.CanvasTexture(colCanvas);
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = 8;
  map.needsUpdate = true;

  const bumpMap = new THREE.CanvasTexture(bumpCanvas);
  bumpMap.anisotropy = 8;
  bumpMap.needsUpdate = true;

  cachedPerforated = { map, bumpMap };
  return cachedPerforated;
}

export function getHexMeshTextures(): HexMeshTexBundle {
  if (cachedHexMesh) return cachedHexMesh;

  const size = 256;
  const alphaCanvas = document.createElement("canvas");
  alphaCanvas.width = size;
  alphaCanvas.height = size;
  const aCtx = alphaCanvas.getContext("2d")!;

  const bumpCanvas = document.createElement("canvas");
  bumpCanvas.width = size;
  bumpCanvas.height = size;
  const bCtx = bumpCanvas.getContext("2d")!;

  // White = solid steel mesh, Black = open perforation hole
  aCtx.fillStyle = "#ffffff";
  aCtx.fillRect(0, 0, size, size);

  bCtx.fillStyle = "#e8e8e8";
  bCtx.fillRect(0, 0, size, size);

  const hexR = 9.2;
  const dx = hexR * 2.15;
  const dy = hexR * 1.85;
  const drawHex = (ctx: CanvasRenderingContext2D, cx: number, cy: number, r: number, color: string) => {
    ctx.fillStyle = color;
    ctx.beginPath();
    for (let i = 0; i < 6; i++) {
      const ang = (Math.PI / 3) * i + Math.PI / 6;
      const hx = cx + r * Math.cos(ang);
      const hy = cy + r * Math.sin(ang);
      if (i === 0) ctx.moveTo(hx, hy);
      else ctx.lineTo(hx, hy);
    }
    ctx.closePath();
    ctx.fill();
  };

  for (let row = -1; row < size / dy + 2; row++) {
    for (let col = -1; col < size / dx + 2; col++) {
      const cx = col * dx + (row % 2 === 0 ? 0 : dx * 0.5);
      const cy = row * dy;
      drawHex(aCtx, cx, cy, hexR * 0.84, "#000000");
      drawHex(bCtx, cx, cy, hexR * 0.84, "#101010");
    }
  }

  const mk = (c: HTMLCanvasElement) => {
    const t = new THREE.CanvasTexture(c);
    t.wrapS = THREE.RepeatWrapping;
    t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(6, 14);
    t.anisotropy = 8;
    t.needsUpdate = true;
    return t;
  };

  cachedHexMesh = {
    alphaMap: mk(alphaCanvas),
    bumpMap: mk(bumpCanvas),
  };
  return cachedHexMesh;
}

export function getSteelRoughnessTexture(): THREE.CanvasTexture {
  if (cachedSteelRough) return cachedSteelRough;
  const size = 256;
  const c = document.createElement("canvas");
  c.width = size;
  c.height = size;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = "#929292";
  ctx.fillRect(0, 0, size, size);

  let seed = 9182;
  const rand = () => {
    seed = (seed * 16807) % 2147483647;
    return (seed - 1) / 2147483646;
  };
  for (let i = 0; i < 3200; i++) {
    const x = rand() * size;
    const y = rand() * size;
    const v = Math.floor(125 + rand() * 48);
    ctx.fillStyle = `rgb(${v},${v},${v})`;
    ctx.fillRect(x, y, 2, 1.5);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(2, 4);
  tex.needsUpdate = true;
  cachedSteelRough = tex;
  return tex;
}

export function getCeilingTileTextures(): THREE.CanvasTexture {
  if (cachedCeiling) return cachedCeiling;
  const size = 512;
  const c = document.createElement("canvas");
  c.width = size;
  c.height = size;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = "#e2e6ec";
  ctx.fillRect(0, 0, size, size);
  ctx.strokeStyle = "#b4bcc7";
  ctx.lineWidth = 6;
  for (const p of [0, 256, 512]) {
    ctx.beginPath();
    ctx.moveTo(p, 0);
    ctx.lineTo(p, size);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(0, p);
    ctx.lineTo(size, p);
    ctx.stroke();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(11, 8.5);
  tex.needsUpdate = true;
  cachedCeiling = tex;
  return tex;
}

export function getCracHmiTexture(): THREE.CanvasTexture {
  if (cachedCracHmi) return cachedCracHmi;
  const w = 256;
  const h = 160;
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d")!;

  ctx.fillStyle = "#081221";
  ctx.fillRect(0, 0, w, h);
  ctx.strokeStyle = "#1e3a5f";
  ctx.lineWidth = 3;
  ctx.strokeRect(2, 2, w - 4, h - 4);

  // Header bar
  ctx.fillStyle = "#0f233c";
  ctx.fillRect(4, 4, w - 8, 28);
  ctx.fillStyle = "#7dd3fc";
  ctx.font = "bold 12px monospace";
  ctx.fillText("NETCOL CRAC", 12, 22);

  // Status badge
  ctx.fillStyle = "#064e3b";
  ctx.fillRect(156, 8, 86, 20);
  ctx.fillStyle = "#34d399";
  ctx.font = "bold 10px monospace";
  ctx.fillText("COOLING ON", 166, 22);

  // Supply temp & Humidity readouts
  ctx.fillStyle = "#38bdf8";
  ctx.font = "bold 28px monospace";
  ctx.fillText("22.4°C", 14, 72);
  ctx.fillStyle = "#94a3b8";
  ctx.font = "11px monospace";
  ctx.fillText("SUPPLY AIR", 14, 90);

  ctx.fillStyle = "#e2e8f0";
  ctx.font = "bold 20px monospace";
  ctx.fillText("45% RH", 150, 68);
  ctx.fillStyle = "#94a3b8";
  ctx.font = "11px monospace";
  ctx.fillText("EC FAN 68%", 150, 88);

  // Bottom airflow bar chart
  ctx.fillStyle = "#0f1d30";
  ctx.fillRect(14, 106, w - 28, 38);
  const bars = [0.55, 0.68, 0.72, 0.65, 0.7, 0.68, 0.74, 0.68];
  bars.forEach((v, idx) => {
    const bh = v * 26;
    ctx.fillStyle = idx === 7 ? "#34d399" : "#0ea5e9";
    ctx.fillRect(22 + idx * 27, 138 - bh, 18, bh);
  });

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  tex.needsUpdate = true;
  cachedCracHmi = tex;
  return tex;
}

export function getSwitchFaceplateTexture(role: "leaf" | "spine" | "border"): THREE.CanvasTexture {
  const cached = switchFaceCache.get(role);
  if (cached) return cached;

  const w = 512;
  const h = 96;
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d")!;

  // Brushed dark charcoal switch faceplate
  ctx.fillStyle = role === "spine" ? "#1e2733" : role === "border" ? "#262335" : "#1c222b";
  ctx.fillRect(0, 0, w, h);
  ctx.strokeStyle = "#485466";
  ctx.lineWidth = 2;
  ctx.strokeRect(2, 2, w - 4, h - 4);

  // Left management + console ports
  ctx.fillStyle = "#10141b";
  ctx.fillRect(14, 18, 22, 24);
  ctx.fillRect(14, 52, 22, 24);
  ctx.fillStyle = "#38bdf8";
  ctx.fillRect(42, 24, 6, 6);
  ctx.fillStyle = "#22c55e";
  ctx.fillRect(42, 36, 6, 6);

  // 2x24 SFP+ / RJ45 port cages in 4 blocks
  for (let blk = 0; blk < 4; blk++) {
    const bx = 66 + blk * 98;
    ctx.fillStyle = "#2b3544";
    ctx.fillRect(bx - 3, 14, 92, 68);
    for (let col = 0; col < 6; col++) {
      for (let row = 0; row < 2; row++) {
        const px = bx + col * 14.5;
        const py = 19 + row * 31;
        ctx.fillStyle = "#090d12";
        ctx.fillRect(px, py, 11, 22);
        ctx.strokeStyle = "#526072";
        ctx.lineWidth = 0.8;
        ctx.strokeRect(px, py, 11, 22);
        // Tiny crisp link LED
        ctx.fillStyle = (col + blk + row) % 3 === 0 ? "#22c55e" : "#16a34a";
        ctx.fillRect(px + 2, py - 4, 4, 2.5);
      }
    }
  }

  // Right dual PSU status indicators
  ctx.fillStyle = "#0f141c";
  ctx.fillRect(464, 18, 34, 60);
  ctx.fillStyle = "#22c55e";
  ctx.beginPath();
  ctx.arc(481, 34, 3.5, 0, Math.PI * 2);
  ctx.arc(481, 62, 3.5, 0, Math.PI * 2);
  ctx.fill();

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  tex.needsUpdate = true;
  switchFaceCache.set(role, tex);
  return tex;
}

export function getServerFaceplateTexture(
  variant: "compute" | "scrubber" | "target_alert" | "target_isolated"
): THREE.CanvasTexture {
  const cached = serverFaceCache.get(variant);
  if (cached) return cached;

  const w = 512;
  const h = 144;
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d")!;

  ctx.fillStyle = "#171c23";
  ctx.fillRect(0, 0, w, h);
  ctx.strokeStyle = "#374151";
  ctx.lineWidth = 2;
  ctx.strokeRect(2, 2, w - 4, h - 4);

  // 8x 2.5" NVMe / SAS hot-swap drive bays (4 cols x 2 rows)
  for (let col = 0; col < 4; col++) {
    for (let row = 0; row < 2; row++) {
      const dx = 22 + col * 106;
      const dy = 16 + row * 58;
      ctx.fillStyle = "#0e1217";
      ctx.fillRect(dx, dy, 98, 48);
      ctx.strokeStyle = "#303947";
      ctx.lineWidth = 1.2;
      ctx.strokeRect(dx, dy, 98, 48);

      // Perforated drive front grille
      ctx.fillStyle = "#202731";
      for (let s = 0; s < 5; s++) {
        ctx.fillRect(dx + 8 + s * 11, dy + 10, 7, 28);
      }

      // Metallic release latch button
      ctx.fillStyle =
        variant === "target_alert" && col === 0
          ? "#ef4444"
          : variant === "target_isolated" && col === 0
            ? "#f59e0b"
            : variant === "scrubber"
              ? "#a855f7"
              : "#94a3b8";
      ctx.fillRect(dx + 72, dy + 12, 16, 24);

      // Drive activity micro LED
      ctx.fillStyle =
        variant === "target_alert"
          ? "#ef4444"
          : variant === "target_isolated"
            ? "#f59e0b"
            : variant === "scrubber"
              ? "#c084fc"
              : "#22c55e";
      ctx.fillRect(dx + 8, dy + 4, 6, 3);
    }
  }

  // Right status control panel (power, UID, fault LEDs)
  ctx.fillStyle = "#202732";
  ctx.fillRect(454, 16, 42, 112);
  ctx.fillStyle = variant === "target_alert" ? "#ef4444" : variant === "target_isolated" ? "#f59e0b" : "#22c55e";
  ctx.beginPath();
  ctx.arc(475, 38, 5, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = "#38bdf8";
  ctx.fillRect(467, 62, 16, 8);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  tex.needsUpdate = true;
  serverFaceCache.set(variant, tex);
  return tex;
}
