import { useEffect, useRef, useState } from "react";

interface Waypoint {
  x: number;
  y: number;
  name: string;
  type: "route" | "ok" | "skip";
}

interface AtlasScenario {
  label: string;
  prompt: string;
  bearing: string;
  filename: string;
  waypoints: Waypoint[];
}

const SCENARIOS: Record<"hoses" | "paneer", AtlasScenario> = {
  hoses: {
    label: "I. Hoses Atlas",
    prompt:
      "“Find all agricultural hoses on this website and collect product names, product codes, diameters, materials, lengths, and prices.”",
    bearing: "SEARCH → PAGINATE → DETAIL SPECS",
    filename: "Agricultural_Hoses_Research.xlsx",
    waypoints: [
      { x: 0.12, y: 0.54, name: "Harbor (Home)", type: "route" },
      { x: 0.34, y: 0.36, name: "Search 'hoses'", type: "route" },
      { x: 0.58, y: 0.22, name: "Hose 101", type: "ok" },
      { x: 0.59, y: 0.74, name: "Sprinkler (Skip)", type: "skip" },
      { x: 0.84, y: 0.46, name: "Hose 202", type: "ok" },
    ],
  },
  paneer: {
    label: "II. Recipes Atlas",
    prompt:
      "“Find all recipes containing paneer on this website. Collect recipe names, cook times, servings, ingredients, and instructions.”",
    bearing: "SEARCH → IGNORE SIDEBARS → EXTRACT",
    filename: "Paneer_Recipes.xlsx",
    waypoints: [
      { x: 0.12, y: 0.54, name: "Home Index", type: "route" },
      { x: 0.35, y: 0.38, name: "Search 'paneer'", type: "route" },
      { x: 0.58, y: 0.24, name: "Palak Paneer", type: "ok" },
      { x: 0.6, y: 0.75, name: "Sidebar Ad (Skip)", type: "skip" },
      { x: 0.84, y: 0.47, name: "Kadai Paneer", type: "ok" },
    ],
  },
};

export function ExpeditionMap() {
  const [scenario, setScenario] = useState<"hoses" | "paneer">("hoses");
  const [visibleStep, setVisibleStep] = useState(5);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const active = SCENARIOS[scenario];

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    function draw() {
      if (!canvas || !ctx) return;
      const w = canvas.clientWidth || 520;
      const h = 230;
      const dpr = window.devicePixelRatio || 2;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      // Ivory map sheet
      ctx.fillStyle = "#FFFDF8";
      ctx.fillRect(0, 0, w, h);

      // Subtle engraved latitude & longitude grid
      ctx.strokeStyle = "#ECE5D4";
      ctx.lineWidth = 1;
      for (let x = 44; x < w; x += 64) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
        ctx.stroke();
      }
      for (let y = 38; y < h; y += 52) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
      }

      // Copperplate compass rose (top right)
      const cx = w - 38;
      const cy = 36;
      ctx.strokeStyle = "#C8BFA8";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(cx, cy, 15, 0, Math.PI * 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(cx, cy - 19);
      ctx.lineTo(cx, cy + 19);
      ctx.moveTo(cx - 19, cy);
      ctx.lineTo(cx + 19, cy);
      ctx.stroke();
      ctx.fillStyle = "#B56E2B";
      ctx.font = "bold 9px Georgia, serif";
      ctx.fillText("N", cx - 3.5, cy - 21);

      const pts = active.waypoints.slice(0, visibleStep);
      const links: [number, number][] = [
        [0, 1],
        [1, 2],
        [1, 3],
        [1, 4],
      ];

      // Curved dashed explorer ink trails
      links.forEach(([from, to]) => {
        if (to >= pts.length) return;
        const a = pts[from];
        const b = pts[to];
        const ax = a.x * w;
        const ay = a.y * h;
        const bx = b.x * w;
        const by = b.y * h;

        ctx.beginPath();
        ctx.moveTo(ax, ay);
        ctx.quadraticCurveTo((ax + bx) / 2, (ay + by) / 2 - 16, bx, by);
        ctx.strokeStyle = b.type === "skip" ? "#B56E2B" : "#264E36";
        ctx.lineWidth = b.type === "skip" ? 1.2 : 1.8;
        ctx.setLineDash(b.type === "skip" ? [3, 4] : [6, 3]);
        ctx.stroke();
        ctx.setLineDash([]);
      });

      // Draw waypoints
      pts.forEach((p) => {
        const px = p.x * w;
        const py = p.y * h;
        if (p.type === "ok") {
          ctx.fillStyle = "#264E36";
          ctx.beginPath();
          ctx.arc(px, py, 6.5, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "#FFFDF8";
          ctx.lineWidth = 2;
          ctx.stroke();
        } else if (p.type === "skip") {
          ctx.strokeStyle = "#B56E2B";
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.moveTo(px - 5.5, py - 5.5);
          ctx.lineTo(px + 5.5, py + 5.5);
          ctx.moveTo(px + 5.5, py - 5.5);
          ctx.lineTo(px - 5.5, py + 5.5);
          ctx.stroke();
        } else {
          ctx.fillStyle = "#FFFDF8";
          ctx.strokeStyle = "#1F2421";
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(px, py, 5.5, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
        }

        ctx.fillStyle = "#1F2421";
        ctx.font = "11px Georgia, serif";
        ctx.textAlign = "center";
        ctx.fillText(p.name, px, py + 21);
      });
      ctx.textAlign = "left";
    }

    draw();
    window.addEventListener("resize", draw);
    return () => window.removeEventListener("resize", draw);
  }, [active, visibleStep]);

  return (
    <div className="border border-[#1F2421] bg-[#FAF6EC] p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8D0BE] pb-2.5">
        <div className="font-mono-atlas text-[11px] uppercase tracking-wider font-bold text-[#1F2421]">
          Live Expedition Map · {active.bearing}
        </div>
        <div className="flex items-center gap-1.5 font-mono-atlas text-[11px]">
          <button
            type="button"
            onClick={() => {
              setScenario("hoses");
              setVisibleStep(5);
            }}
            className={`px-2.5 py-1 transition ${
              scenario === "hoses"
                ? "bg-[#264E36] text-[#FFFDF8]"
                : "border border-[#C8BFA8] bg-[#FFFDF8] text-[#4A4E47] hover:border-[#1F2421]"
            }`}
          >
            I. Hoses
          </button>
          <button
            type="button"
            onClick={() => {
              setScenario("paneer");
              setVisibleStep(5);
            }}
            className={`px-2.5 py-1 transition ${
              scenario === "paneer"
                ? "bg-[#264E36] text-[#FFFDF8]"
                : "border border-[#C8BFA8] bg-[#FFFDF8] text-[#4A4E47] hover:border-[#1F2421]"
            }`}
          >
            II. Recipes
          </button>
        </div>
      </div>

      <canvas
        ref={canvasRef}
        className="w-full block border border-[#D8D0BE] bg-[#FFFDF8]"
        style={{ height: 230 }}
      />

      <div className="bg-[#FFFDF8] border border-[#DDD5C3] p-3 space-y-1.5">
        <div className="flex items-center justify-between font-mono-atlas text-[11px]">
          <span className="text-[#264E36] font-semibold">
            OUTPUT: {active.filename}
          </span>
          <button
            type="button"
            onClick={() => setVisibleStep((s) => (s >= 5 ? 1 : s + 1))}
            className="text-[#B56E2B] font-bold hover:underline"
          >
            ▶ Step Explorer ({visibleStep}/5)
          </button>
        </div>
        <p className="font-folio italic text-xs text-[#4A4E47] leading-relaxed">
          {active.prompt}
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 font-mono-atlas text-[10px] text-[#6E685C]">
        <span>● GREEN: VERIFIED SPECIMEN &nbsp; ✕ COPPER: SKIPPED NOISE &nbsp; ○ ROUTE</span>
        <span>SAME ENGINE · ZERO HARDCODING</span>
      </div>
    </div>
  );
}
