/** Dataloom "Over-Under Weave" brand mark in the Terracotta Silk palette. */

export function DataloomLogo({ className = "w-6 h-6" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-label="Dataloom"
    >
      <rect width="64" height="64" rx="16" fill="url(#dataloomTerracottaGrad)" />
      {/* Horizontal silk weft threads */}
      <rect x="13" y="21" width="38" height="7" rx="3.5" fill="#FBF7F2" fillOpacity="0.96" />
      <rect x="13" y="36" width="38" height="7" rx="3.5" fill="#F3D8C2" />
      {/* Vertical warp threads interlaced */}
      <rect x="21" y="13" width="7" height="38" rx="3.5" fill="#F3D8C2" />
      <rect x="36" y="13" width="7" height="38" rx="3.5" fill="#FBF7F2" fillOpacity="0.96" />
      {/* Over-under weave crossings */}
      <rect x="19" y="21" width="11" height="7" rx="2" fill="#FBF7F2" />
      <rect x="34" y="36" width="11" height="7" rx="2" fill="#F3D8C2" />
      <defs>
        <linearGradient
          id="dataloomTerracottaGrad"
          x1="0"
          y1="0"
          x2="64"
          y2="64"
          gradientUnits="userSpaceOnUse"
        >
          <stop stopColor="#BA5835" />
          <stop offset="1" stopColor="#843419" />
        </linearGradient>
      </defs>
    </svg>
  );
}
