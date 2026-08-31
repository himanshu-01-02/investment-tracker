import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        muted: "hsl(var(--muted))",
        "muted-foreground": "hsl(var(--muted-foreground))",
        border: "hsl(var(--border))",
        primary: "hsl(var(--primary))",
        "primary-foreground": "hsl(var(--primary-foreground))",
        destructive: "hsl(var(--destructive))",
        card: "hsl(var(--card))",
        brand: {
          from: "hsl(var(--brand-from))",
          mid: "hsl(var(--brand-mid))",
          to: "hsl(var(--brand-to))",
        },
        marketing: {
          bg: "hsl(var(--marketing-bg))",
          bg2: "hsl(var(--marketing-bg-2))",
        },
      },
      borderRadius: {
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
      },
      fontFamily: {
        sans: ["var(--font-sans)", "ui-sans-serif", "system-ui"],
        display: ["var(--font-display)", "var(--font-sans)", "ui-sans-serif"],
      },
      backgroundImage: {
        "gradient-brand":
          "linear-gradient(90deg, hsl(var(--brand-from)) 0%, hsl(var(--brand-mid)) 50%, hsl(var(--brand-to)) 100%)",
        "gradient-radial":
          "radial-gradient(ellipse at center, var(--tw-gradient-stops))",
      },
      boxShadow: {
        glow: "0 10px 30px -10px hsl(var(--brand-mid) / 0.55), 0 0 0 1px hsl(var(--brand-from) / 0.25)",
        "glow-violet":
          "0 10px 30px -10px hsl(var(--brand-to) / 0.55), 0 0 0 1px hsl(var(--brand-to) / 0.25)",
      },
    },
  },
  plugins: [],
};

export default config;
