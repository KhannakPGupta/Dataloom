import { useEffect, useRef, useState } from "react";

interface Waypoint {
  x: number;
  y: number;
  name: string;
  type: "route" | "ok" | "skip";
}

interface ResearchScenario {
  prompt: string;
  flow: string;
  filename: string;
  waypoints: Waypoint[];
}

const SCENARIOS: Record<"hoses" | "paneer", ResearchScenario> = {
  hoses: {
    prompt:
      "“Find all agricultural hoses on this website and collect product names, product codes, diameters, materials, lengths, and prices.”",
    flow: "SEARCH → PAGINATE → DETAIL SPECS",
    filename: "Agricultural_Hoses_Research.xlsx",
    waypoints: [
      { x: 0.12, y: 0.54, name: "Homepage", type: "route" },
      { x: 0.34, y: 0.36, name: "Search 'hoses'", type: "route" },
      { x: 0.58, y: 0.22, name: "Hose 101", type: "ok" },
      { x: 0.59, y: 0.74, name: "Sprinkler (Skip)", type: "skip" },
      { x: 0.84, y: 0.46, name: "Hose 202", type: "ok" },
    ],
  },
  paneer: {
    prompt:
      "“Find all recipes containing paneer on this website. Collect recipe names, cook times, servings, ingredients, and instructions.”",
    flow: "SEARCH → FILTER SIDEBARS → EXTRACT",
    filename: "Paneer_Recipes.xlsx",
    waypoints: [
      { x: 0.12, y: 0.54, name: "Homepage", type: "route" },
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
      const h = 215;
      const dpr = window.devicePixelRatio || 2;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      ctx.fillStyle = "#FFFDF8";
      ctx.fillRect(0, 0, w, h);

      // Subtle architectural grid
      ctx.strokeStyle = "#ECE5D4";
      ctx.lineWidth = 1;
      for (let x = 44; x < w; x += 64) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
        ctx.stroke();
      }
      for (let y = 36; y < h; y += 48) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
      }

      const pts = active.waypoints.slice(0, visibleStep);
      const links: [number, number][] = [
        [0, 1],
        [1, 2],
        [1, 3],
        [1, 4],
      ];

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
        ctx.quadraticCurveTo((ax + bx) / 2, (ay + by) / 2 - 14, bx, by);
        ctx.strokeStyle = b.type === "skip" ? "#B56E2B" : "#264E36";
        ctx.lineWidth = b.type === "skip" ? 1.2 : 1.8;
        ctx.setLineDash(b.type === "skip" ? [3, 4] : [6, 3]);
        ctx.stroke();
        ctx.setLineDash([]);
      });

      pts.forEach((p) => {
        const px = p.x * w;
        const py = p.y * h;
        if (p.type === "ok") {
          ctx.fillStyle = "#264E36";
          ctx.beginPath();
          ctx.arc(px, py, 6, 0, Math.PI * 2);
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
        ctx.fillText(p.name, px, py + 20);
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
          Research Workflow · {active.flow}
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
            Agricultural Hoses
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
            Paneer Recipes
          </button>
        </div>
      </div>

      <canvas
        ref={canvasRef}
        className="w-full block border border-[#D8D0BE] bg-[#FFFDF8]"
        style={{ height: 215 }}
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
            ▶ Step Preview ({visibleStep}/5)
          </button>
        </div>
        <p className="font-folio italic text-xs text-[#4A4E47] leading-relaxed">
          {active.prompt}
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 font-mono-atlas text-[10px] text-[#6E685C]">
        <span>● COLLECTED RECORD &nbsp; ✕ SKIPPED PAGE &nbsp; ○ NAVIGATION</span>
        <span>SAME ENGINE · ZERO HARDCODING</span>
      </div>
    </div>
  );
}
