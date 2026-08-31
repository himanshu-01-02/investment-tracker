import * as React from "react";
import { cn } from "@/lib/utils";

/**
 * High-fidelity "3D rendered" AI investment-assistant bot.
 *
 * Built entirely from inline SVG so it ships zero external assets, stays
 * themeable via the --brand-* tokens, and remains a single swap point for
 * a future Lottie or real PNG render.
 *
 * Composition (back → front):
 *   1. Ambient aura + pedestal halo
 *   2. Drop shadow under body
 *   3. Body (torso) with multi-stop metallic gradient + rim light
 *   4. Holographic chest emblem (line chart inside circular cutout)
 *   5. Arms — left resting, right raised "pointing"
 *   6. Head shell + glass visor with cyan eye glow
 *   7. Antenna with glowing tip
 *   8. Foreground sparkles
 */
export function BotIllustration({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 420 520"
      role="img"
      aria-label="AI investment assistant"
      className={cn("h-auto w-full max-w-[420px]", className)}
      xmlns="http://www.w3.org/2000/svg"
    >
      <defs>
        <linearGradient id="bot-shell" x1="15%" y1="0%" x2="85%" y2="100%">
          <stop offset="0%" stopColor="#cbd5e1" />
          <stop offset="22%" stopColor="#94a3b8" />
          <stop offset="48%" stopColor="#475569" />
          <stop offset="78%" stopColor="#1e293b" />
          <stop offset="100%" stopColor="#0b1220" />
        </linearGradient>
        <linearGradient id="bot-shell-dark" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#1e293b" />
          <stop offset="100%" stopColor="#020617" />
        </linearGradient>
        <linearGradient id="bot-visor" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#020617" />
          <stop offset="55%" stopColor="#0b1220" />
          <stop offset="100%" stopColor="#1e293b" />
        </linearGradient>
        <linearGradient id="bot-gloss" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.35" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="bot-accent" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="hsl(188 95% 55%)" />
          <stop offset="55%" stopColor="hsl(217 91% 60%)" />
          <stop offset="100%" stopColor="hsl(270 91% 65%)" />
        </linearGradient>
        <radialGradient id="bot-eye" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#ecfeff" />
          <stop offset="35%" stopColor="hsl(188 95% 70%)" />
          <stop offset="75%" stopColor="hsl(188 95% 50%)" />
          <stop offset="100%" stopColor="hsl(217 91% 35%)" />
        </radialGradient>
        <radialGradient id="bot-halo" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="hsl(217 91% 60%)" stopOpacity="0.55" />
          <stop offset="60%" stopColor="hsl(270 91% 65%)" stopOpacity="0.25" />
          <stop offset="100%" stopColor="hsl(217 91% 60%)" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="bot-aura" cx="50%" cy="40%" r="55%">
          <stop offset="0%" stopColor="hsl(217 91% 60%)" stopOpacity="0.45" />
          <stop offset="100%" stopColor="hsl(217 91% 60%)" stopOpacity="0" />
        </radialGradient>
        <filter id="bot-soft" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="5" />
        </filter>
        <filter id="bot-strong" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="14" />
        </filter>
      </defs>

      {/* Ambient aura */}
      <ellipse cx="210" cy="240" rx="200" ry="240" fill="url(#bot-aura)" filter="url(#bot-strong)" />

      {/* Floor halo + drop shadow */}
      <ellipse cx="210" cy="475" rx="150" ry="22" fill="url(#bot-halo)" filter="url(#bot-soft)" />
      <ellipse cx="210" cy="468" rx="90" ry="9" fill="#000" opacity="0.55" filter="url(#bot-soft)" />

      {/* ========== BODY ========== */}
      <path
        d="M120 280
           C 120 240 160 220 210 220
           C 260 220 300 240 300 280
           L 300 410
           C 300 440 270 460 210 460
           C 150 460 120 440 120 410 Z"
        fill="url(#bot-shell)"
        stroke="url(#bot-accent)"
        strokeOpacity="0.45"
        strokeWidth="1.2"
      />
      <path
        d="M255 235
           C 285 250 300 270 300 290
           L 300 410
           C 300 440 275 458 235 460
           L 245 425 L 250 350 Z"
        fill="url(#bot-shell-dark)"
        opacity="0.55"
      />
      <path
        d="M125 285
           C 130 250 160 230 195 226
           L 188 248
           C 165 256 145 275 138 300 Z"
        fill="#ffffff"
        opacity="0.18"
      />

      {/* Chest cutout + holographic chart */}
      <circle cx="210" cy="335" r="52" fill="url(#bot-shell-dark)" />
      <circle cx="210" cy="335" r="50" fill="#020617" />
      <circle cx="210" cy="335" r="50" fill="none" stroke="url(#bot-accent)" strokeWidth="1.8" />
      <g transform="translate(210,335)">
        <circle r="42" fill="hsl(217 91% 60% / 0.08)" />
        <polyline
          points="-28,12 -16,-4 -4,6 10,-10 22,2 28,-12"
          fill="none"
          stroke="url(#bot-accent)"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <polyline
          points="22,-12 28,-12 28,-6"
          fill="none"
          stroke="url(#bot-accent)"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="-28" cy="12" r="2.5" fill="hsl(188 95% 75%)" />
        <circle cx="28" cy="-12" r="2.5" fill="hsl(270 91% 80%)" />
      </g>
      <circle cx="210" cy="335" r="60" fill="hsl(217 91% 60%)" opacity="0.25" filter="url(#bot-soft)" />

      {/* Neck collar */}
      <rect x="186" y="208" width="48" height="22" rx="6" fill="url(#bot-shell-dark)" />
      <rect x="186" y="208" width="48" height="22" rx="6" fill="none" stroke="url(#bot-accent)" strokeOpacity="0.4" />

      {/* ========== LEFT ARM (resting) ========== */}
      <g>
        <path
          d="M118 280
             C 92 290 78 320 82 360
             C 86 400 100 420 122 422
             L 132 388
             C 118 380 110 360 114 340
             C 118 320 130 308 142 304 Z"
          fill="url(#bot-shell)"
          stroke="url(#bot-accent)"
          strokeOpacity="0.35"
        />
        <circle cx="124" cy="280" r="18" fill="url(#bot-shell)" stroke="url(#bot-accent)" strokeOpacity="0.4" />
        <circle cx="120" cy="276" r="6" fill="#ffffff" opacity="0.22" />
        <ellipse cx="122" cy="424" rx="14" ry="11" fill="url(#bot-shell)" stroke="url(#bot-accent)" strokeOpacity="0.4" />
      </g>

      {/* ========== RIGHT ARM (raised, pointing) ========== */}
      <g transform="rotate(-22 300 270)">
        <path
          d="M298 270
             C 320 260 340 240 348 210
             C 354 184 348 150 332 130
             L 312 138
             C 322 158 322 180 314 196
             C 306 212 290 224 274 230 Z"
          fill="url(#bot-shell)"
          stroke="url(#bot-accent)"
          strokeOpacity="0.35"
        />
        <circle cx="300" cy="272" r="18" fill="url(#bot-shell)" stroke="url(#bot-accent)" strokeOpacity="0.4" />
        <circle cx="304" cy="268" r="6" fill="#ffffff" opacity="0.22" />
        <ellipse cx="330" cy="128" rx="13" ry="10" fill="url(#bot-shell)" stroke="url(#bot-accent)" strokeOpacity="0.4" />
        <circle cx="338" cy="118" r="4" fill="hsl(188 95% 75%)" />
        <circle cx="338" cy="118" r="10" fill="hsl(188 95% 55%)" opacity="0.55" filter="url(#bot-soft)" />
      </g>

      {/* ========== HEAD ========== */}
      <g>
        <path
          d="M140 100
             C 140 70 170 50 210 50
             C 250 50 280 70 280 100
             L 280 190
             C 280 210 260 220 210 220
             C 160 220 140 210 140 190 Z"
          fill="url(#bot-shell)"
          stroke="url(#bot-accent)"
          strokeOpacity="0.45"
          strokeWidth="1.2"
        />
        <path
          d="M260 70 C 275 84 280 102 280 120 L 280 196 C 280 212 268 220 248 222 L 245 130 Z"
          fill="url(#bot-shell-dark)"
          opacity="0.55"
        />
        <path
          d="M152 96 C 158 72 184 56 212 56 C 215 64 213 78 200 84 C 184 92 168 102 158 116 Z"
          fill="#ffffff"
          opacity="0.18"
        />
        {/* Ear pods */}
        <rect x="130" y="120" width="14" height="40" rx="6" fill="url(#bot-shell-dark)" stroke="url(#bot-accent)" strokeOpacity="0.45" />
        <rect x="276" y="120" width="14" height="40" rx="6" fill="url(#bot-shell-dark)" stroke="url(#bot-accent)" strokeOpacity="0.45" />
        <circle cx="137" cy="140" r="3" fill="hsl(188 95% 55%)" />
        <circle cx="283" cy="140" r="3" fill="hsl(270 91% 65%)" />

        {/* Visor */}
        <rect x="160" y="110" width="100" height="68" rx="22" fill="url(#bot-visor)" />
        <rect x="160" y="110" width="100" height="68" rx="22" fill="none" stroke="url(#bot-accent)" strokeWidth="1.4" />
        <rect x="166" y="116" width="88" height="56" rx="18" fill="hsl(217 91% 30% / 0.25)" />
        <rect x="166" y="116" width="88" height="24" rx="14" fill="url(#bot-gloss)" />

        {/* Eyes */}
        <ellipse cx="190" cy="146" rx="14" ry="10" fill="url(#bot-eye)" />
        <ellipse cx="230" cy="146" rx="14" ry="10" fill="url(#bot-eye)" />
        <ellipse cx="187" cy="142" rx="5" ry="3" fill="#ffffff" opacity="0.95" />
        <ellipse cx="227" cy="142" rx="5" ry="3" fill="#ffffff" opacity="0.95" />
        <ellipse cx="190" cy="146" rx="22" ry="16" fill="hsl(188 95% 55%)" opacity="0.35" filter="url(#bot-soft)" />
        <ellipse cx="230" cy="146" rx="22" ry="16" fill="hsl(188 95% 55%)" opacity="0.35" filter="url(#bot-soft)" />
      </g>

      {/* Antenna */}
      <line x1="210" y1="48" x2="210" y2="22" stroke="url(#bot-accent)" strokeWidth="3" strokeLinecap="round" />
      <circle cx="210" cy="18" r="6" fill="url(#bot-accent)" />
      <circle cx="210" cy="18" r="12" fill="hsl(188 95% 55%)" opacity="0.55" filter="url(#bot-soft)" />

      {/* Foreground sparkles */}
      <g fill="hsl(188 95% 75%)">
        <circle cx="80" cy="180" r="2" opacity="0.85" />
        <circle cx="350" cy="220" r="1.8" opacity="0.7" />
        <circle cx="370" cy="350" r="1.6" opacity="0.85" />
        <circle cx="60" cy="380" r="2" opacity="0.6" />
        <circle cx="380" cy="80" r="1.6" opacity="0.8" />
      </g>
    </svg>
  );
}
