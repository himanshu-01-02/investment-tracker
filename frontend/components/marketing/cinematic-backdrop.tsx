import * as React from "react";

/**
 * Cinematic backdrop for the auth screen — layered SVG:
 *   • dotted "world map" plane along the bottom
 *   • subtle city skyline silhouette with lit windows
 *   • stock-chart lines climbing across the frame
 *   • floating holographic price tickers
 *   • soft glowing orbs / particles
 *
 * Pure decoration — no client JS, no external assets, themed via the
 * existing --brand-* tokens so colors stay consistent with the cards.
 */
export function CinematicBackdrop() {
  return (
    <svg
      aria-hidden
      className="pointer-events-none absolute inset-0 h-full w-full"
      viewBox="0 0 1440 900"
      preserveAspectRatio="xMidYMid slice"
      xmlns="http://www.w3.org/2000/svg"
    >
      <defs>
        <linearGradient id="bd-chart-a" x1="0%" y1="100%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="hsl(188 95% 55%)" stopOpacity="0" />
          <stop offset="40%" stopColor="hsl(188 95% 55%)" stopOpacity="0.55" />
          <stop offset="100%" stopColor="hsl(270 91% 65%)" stopOpacity="0.9" />
        </linearGradient>
        <linearGradient id="bd-chart-b" x1="0%" y1="100%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="hsl(270 91% 65%)" stopOpacity="0" />
          <stop offset="100%" stopColor="hsl(217 91% 60%)" stopOpacity="0.7" />
        </linearGradient>
        <linearGradient id="bd-chart-fill" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="hsl(217 91% 60%)" stopOpacity="0.18" />
          <stop offset="100%" stopColor="hsl(217 91% 60%)" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="bd-skyline" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="hsl(220 50% 12%)" stopOpacity="0.9" />
          <stop offset="100%" stopColor="hsl(220 60% 4%)" stopOpacity="1" />
        </linearGradient>
        <radialGradient id="bd-orb-cyan" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="hsl(188 95% 55%)" stopOpacity="0.55" />
          <stop offset="100%" stopColor="hsl(188 95% 55%)" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="bd-orb-violet" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="hsl(270 91% 65%)" stopOpacity="0.55" />
          <stop offset="100%" stopColor="hsl(270 91% 65%)" stopOpacity="0" />
        </radialGradient>
        <filter id="bd-blur" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="14" />
        </filter>
        <filter id="bd-blur-soft" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="3" />
        </filter>
        <pattern id="bd-dots" width="14" height="14" patternUnits="userSpaceOnUse">
          <circle cx="1.5" cy="1.5" r="1.1" fill="hsl(217 91% 60%)" opacity="0.5" />
        </pattern>
      </defs>

      {/* Ambient glow orbs */}
      <circle cx="220" cy="180" r="260" fill="url(#bd-orb-cyan)" filter="url(#bd-blur)" />
      <circle cx="1180" cy="240" r="300" fill="url(#bd-orb-violet)" filter="url(#bd-blur)" />
      <circle cx="780" cy="720" r="320" fill="url(#bd-orb-cyan)" filter="url(#bd-blur)" opacity="0.7" />

      {/* Dotted "world map" plane along the bottom */}
      <g transform="translate(0,640)" opacity="0.6">
        <path
          d="M0 220 Q 360 80 720 160 T 1440 120 L1440 260 L0 260 Z"
          fill="url(#bd-dots)"
        />
      </g>

      {/* City skyline silhouette */}
      <g opacity="0.85">
        <path
          d="M0 720
             L60 720 L60 660 L100 660 L100 700 L150 700 L150 600 L210 600 L210 700 L255 700 L255 640 L300 640 L300 700 L360 700 L360 560 L410 560 L410 700 L470 700 L470 620 L520 620 L520 700 L585 700 L585 540 L640 540 L640 700 L700 700 L700 600 L755 600 L755 700 L810 700 L810 640 L870 640 L870 700 L930 700 L930 580 L990 580 L990 700 L1050 700 L1050 620 L1110 620 L1110 700 L1175 700 L1175 560 L1230 560 L1230 700 L1290 700 L1290 660 L1350 660 L1350 700 L1440 700 L1440 900 L0 900 Z"
          fill="url(#bd-skyline)"
        />
        {/* Lit windows */}
        <g fill="hsl(188 95% 75%)">
          <rect x="160" y="615" width="3" height="6" opacity="0.9" />
          <rect x="170" y="625" width="3" height="6" opacity="0.7" />
          <rect x="180" y="615" width="3" height="6" opacity="0.85" />
          <rect x="190" y="635" width="3" height="6" opacity="0.6" />
          <rect x="370" y="575" width="3" height="6" opacity="0.95" />
          <rect x="380" y="585" width="3" height="6" opacity="0.7" />
          <rect x="390" y="595" width="3" height="6" opacity="0.85" />
          <rect x="600" y="555" width="3" height="6" opacity="0.9" />
          <rect x="610" y="565" width="3" height="6" opacity="0.7" />
          <rect x="620" y="575" width="3" height="6" opacity="0.85" />
          <rect x="940" y="595" width="3" height="6" opacity="0.85" />
          <rect x="950" y="605" width="3" height="6" opacity="0.65" />
          <rect x="960" y="615" width="3" height="6" opacity="0.9" />
          <rect x="1190" y="575" width="3" height="6" opacity="0.85" />
          <rect x="1200" y="585" width="3" height="6" opacity="0.7" />
          <rect x="1210" y="595" width="3" height="6" opacity="0.95" />
        </g>
      </g>

      {/* Stock chart filled area */}
      <path
        d="M0 520 L120 470 L240 500 L360 420 L500 460 L640 360 L780 400 L920 300 L1060 340 L1200 240 L1320 280 L1440 200 L1440 720 L0 720 Z"
        fill="url(#bd-chart-fill)"
        opacity="0.7"
      />
      {/* Stock chart primary line */}
      <path
        d="M0 520 L120 470 L240 500 L360 420 L500 460 L640 360 L780 400 L920 300 L1060 340 L1200 240 L1320 280 L1440 200"
        fill="none"
        stroke="url(#bd-chart-a)"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        filter="url(#bd-blur-soft)"
      />
      <path
        d="M0 520 L120 470 L240 500 L360 420 L500 460 L640 360 L780 400 L920 300 L1060 340 L1200 240 L1320 280 L1440 200"
        fill="none"
        stroke="url(#bd-chart-a)"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Secondary fainter chart line */}
      <path
        d="M0 600 L160 560 L320 590 L480 520 L640 540 L800 470 L960 490 L1120 420 L1280 440 L1440 380"
        fill="none"
        stroke="url(#bd-chart-b)"
        strokeWidth="1.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        opacity="0.7"
        strokeDasharray="4 5"
      />

      {/* Chart data nodes */}
      <g>
        {[
          [240, 500],
          [500, 460],
          [780, 400],
          [1060, 340],
          [1320, 280],
        ].map(([cx, cy], i) => (
          <g key={i}>
            <circle cx={cx} cy={cy} r="6" fill="hsl(188 95% 55%)" opacity="0.25" />
            <circle cx={cx} cy={cy} r="3" fill="hsl(188 95% 75%)" />
          </g>
        ))}
      </g>

      {/* Floating holographic tickers (top-right + mid-left) */}
      <g opacity="0.55" fontFamily="ui-monospace, monospace" fontSize="11">
        <g transform="translate(960,90)">
          <rect width="120" height="34" rx="6" fill="hsl(220 60% 10% / 0.7)" stroke="hsl(188 95% 55% / 0.45)" />
          <text x="10" y="14" fill="hsl(188 95% 75%)">NIFTY</text>
          <text x="10" y="28" fill="hsl(160 80% 60%)">▲ 22,415  +0.82%</text>
        </g>
        <g transform="translate(1100,135)">
          <rect width="120" height="34" rx="6" fill="hsl(220 60% 10% / 0.7)" stroke="hsl(270 91% 65% / 0.45)" />
          <text x="10" y="14" fill="hsl(270 91% 80%)">S&amp;P 500</text>
          <text x="10" y="28" fill="hsl(160 80% 60%)">▲ 5,372  +0.41%</text>
        </g>
        <g transform="translate(60,300)">
          <rect width="120" height="34" rx="6" fill="hsl(220 60% 10% / 0.7)" stroke="hsl(188 95% 55% / 0.45)" />
          <text x="10" y="14" fill="hsl(188 95% 75%)">GOLD/g</text>
          <text x="10" y="28" fill="hsl(160 80% 60%)">▲ ₹7,182  +1.10%</text>
        </g>
      </g>

      {/* Floating particles */}
      <g fill="hsl(188 95% 75%)">
        <circle cx="180" cy="120" r="1.5" opacity="0.9" />
        <circle cx="420" cy="80" r="1.2" opacity="0.6" />
        <circle cx="640" cy="160" r="1.6" opacity="0.85" />
        <circle cx="980" cy="500" r="1.4" opacity="0.7" />
        <circle cx="1280" cy="420" r="1.6" opacity="0.9" />
        <circle cx="200" cy="560" r="1.2" opacity="0.55" />
      </g>
    </svg>
  );
}
