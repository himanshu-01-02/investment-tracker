import * as React from "react";
import { cn } from "@/lib/utils";

/**
 * Stylised gold-bars illustration. Three stacked bars on a glowing
 * holographic platform with concentric rings, particles, and rim light.
 * Single swap-point if a real 3D render gets commissioned later.
 */
export function GoldBarsIllustration({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 320 240"
      role="img"
      aria-label="Physical gold illustration"
      className={cn("h-auto w-full max-w-[320px]", className)}
      xmlns="http://www.w3.org/2000/svg"
    >
      <defs>
        <linearGradient id="g-bar-front" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#fde68a" />
          <stop offset="35%" stopColor="#f6c454" />
          <stop offset="70%" stopColor="#d97706" />
          <stop offset="100%" stopColor="#7c2d12" />
        </linearGradient>
        <linearGradient id="g-bar-side" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#b45309" />
          <stop offset="100%" stopColor="#451a03" />
        </linearGradient>
        <linearGradient id="g-bar-top" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#fffbeb" />
          <stop offset="60%" stopColor="#fef3c7" />
          <stop offset="100%" stopColor="#f59e0b" />
        </linearGradient>
        <radialGradient id="g-halo" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="hsl(188 95% 55%)" stopOpacity="0.75" />
          <stop offset="55%" stopColor="hsl(217 91% 60%)" stopOpacity="0.3" />
          <stop offset="100%" stopColor="hsl(217 91% 60%)" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="g-halo-violet" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="hsl(270 91% 65%)" stopOpacity="0.5" />
          <stop offset="100%" stopColor="hsl(270 91% 65%)" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="g-ring" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="hsl(188 95% 55%)" />
          <stop offset="50%" stopColor="hsl(217 91% 60%)" />
          <stop offset="100%" stopColor="hsl(270 91% 65%)" />
        </linearGradient>
        <linearGradient id="g-rim" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="hsl(48 96% 76%)" stopOpacity="0" />
          <stop offset="50%" stopColor="hsl(48 96% 80%)" stopOpacity="0.95" />
          <stop offset="100%" stopColor="hsl(48 96% 76%)" stopOpacity="0" />
        </linearGradient>
        <filter id="g-soft" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="3" />
        </filter>
        <filter id="g-bloom" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="1.2" />
        </filter>
      </defs>

      {/* Background bloom */}
      <ellipse cx="160" cy="180" rx="160" ry="40" fill="url(#g-halo)" />
      <ellipse cx="160" cy="190" rx="120" ry="20" fill="url(#g-halo-violet)" />

      {/* Holographic platform — concentric rings */}
      <ellipse
        cx="160"
        cy="182"
        rx="128"
        ry="26"
        fill="none"
        stroke="url(#g-ring)"
        strokeWidth="1.4"
        opacity="0.85"
      />
      <ellipse
        cx="160"
        cy="188"
        rx="108"
        ry="20"
        fill="none"
        stroke="url(#g-ring)"
        strokeWidth="0.9"
        opacity="0.55"
        strokeDasharray="4 5"
      />
      <ellipse
        cx="160"
        cy="194"
        rx="88"
        ry="16"
        fill="none"
        stroke="url(#g-ring)"
        strokeWidth="0.7"
        opacity="0.4"
      />
      <ellipse
        cx="160"
        cy="200"
        rx="62"
        ry="11"
        fill="none"
        stroke="url(#g-ring)"
        strokeWidth="0.5"
        opacity="0.3"
        strokeDasharray="2 4"
      />

      {/* Platform shadow under bars */}
      <ellipse cx="160" cy="182" rx="80" ry="10" fill="#000" opacity="0.6" filter="url(#g-soft)" />

      {/* ===== Bottom bar (front, biggest) ===== */}
      <g transform="translate(96,134)">
        <polygon points="0,16 28,0 132,0 104,16" fill="url(#g-bar-top)" />
        <polygon points="0,16 28,0 132,0 104,16" fill="none" stroke="#92400e" strokeWidth="0.5" />
        <polygon points="0,16 104,16 104,42 0,42" fill="url(#g-bar-front)" />
        <polygon points="0,16 104,16 104,42 0,42" fill="none" stroke="#7c2d12" strokeWidth="0.5" />
        <polygon points="104,16 132,0 132,28 104,42" fill="url(#g-bar-side)" />
        <polygon points="104,16 132,0 132,28 104,42" fill="none" stroke="#7c2d12" strokeWidth="0.5" />
        {/* Rim light on top edge */}
        <polygon points="0,16 104,16 104,17.5 0,17.5" fill="url(#g-rim)" opacity="0.9" />
        <text
          x="22"
          y="33"
          fontSize="6.5"
          fontFamily="ui-monospace, monospace"
          fill="#7c2d12"
          opacity="0.85"
        >
          1100g · 999.9
        </text>
      </g>

      {/* ===== Middle bar ===== */}
      <g transform="translate(102,106)">
        <polygon points="0,16 24,0 116,0 92,16" fill="url(#g-bar-top)" />
        <polygon points="0,16 116,0 116,3 0,19 Z" fill="#fffbeb" opacity="0.55" />
        <polygon points="0,16 116,0 116,0 0,16" fill="none" stroke="#92400e" strokeWidth="0.5" />
        <polygon points="0,16 92,16 92,38 0,38" fill="url(#g-bar-front)" />
        <polygon points="0,16 92,16 92,38 0,38" fill="none" stroke="#7c2d12" strokeWidth="0.5" />
        <polygon points="92,16 116,0 116,22 92,38" fill="url(#g-bar-side)" />
        <polygon points="92,16 116,0 116,22 92,38" fill="none" stroke="#7c2d12" strokeWidth="0.5" />
        <polygon points="0,16 92,16 92,17.5 0,17.5" fill="url(#g-rim)" opacity="0.85" />
      </g>

      {/* ===== Top bar (smallest, brightest) ===== */}
      <g transform="translate(118,82)">
        <polygon points="0,12 18,0 84,0 66,12" fill="url(#g-bar-top)" />
        <polygon points="0,12 84,0 84,2.5 0,14.5 Z" fill="#fffbeb" opacity="0.8" />
        <polygon points="0,12 66,12 66,30 0,30" fill="url(#g-bar-front)" />
        <polygon points="0,12 66,12 66,30 0,30" fill="none" stroke="#7c2d12" strokeWidth="0.5" />
        <polygon points="66,12 84,0 84,18 66,30" fill="url(#g-bar-side)" />
        <polygon points="66,12 84,0 84,18 66,30" fill="none" stroke="#7c2d12" strokeWidth="0.5" />
        <polygon points="0,12 66,12 66,13.5 0,13.5" fill="url(#g-rim)" />
      </g>

      {/* Floating particles */}
      <g filter="url(#g-bloom)">
        <circle cx="72" cy="62" r="2.4" fill="hsl(188 95% 70%)" opacity="0.95">
          <animate attributeName="opacity" values="0.4;1;0.4" dur="3.2s" repeatCount="indefinite" />
        </circle>
        <circle cx="250" cy="48" r="2" fill="hsl(48 96% 80%)" opacity="0.85">
          <animate attributeName="opacity" values="0.3;0.9;0.3" dur="2.6s" repeatCount="indefinite" />
        </circle>
        <circle cx="282" cy="124" r="1.8" fill="hsl(270 91% 75%)" opacity="0.8">
          <animate attributeName="opacity" values="0.4;1;0.4" dur="3.8s" repeatCount="indefinite" />
        </circle>
        <circle cx="48" cy="118" r="2" fill="hsl(48 96% 80%)" opacity="0.85">
          <animate attributeName="opacity" values="0.3;0.95;0.3" dur="3s" repeatCount="indefinite" />
        </circle>
        <circle cx="40" cy="40" r="1.4" fill="hsl(188 95% 70%)" opacity="0.7" />
        <circle cx="290" cy="80" r="1.5" fill="hsl(217 91% 70%)" opacity="0.75" />
      </g>

      {/* Center bottom pulse */}
      <circle cx="160" cy="182" r="3" fill="hsl(188 95% 65%)" opacity="0.8">
        <animate attributeName="r" values="2;5;2" dur="2.8s" repeatCount="indefinite" />
        <animate attributeName="opacity" values="0.8;0.2;0.8" dur="2.8s" repeatCount="indefinite" />
      </circle>
    </svg>
  );
}
