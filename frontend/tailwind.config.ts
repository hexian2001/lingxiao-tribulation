import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        xuan: "var(--xuan)",
        yu: "var(--yu)",
        jin: "var(--jin)",
        zhu: "var(--zhu)",
        yin: "var(--yin)",
        ink: "var(--ink)",
        line: "var(--line)",
      },
      fontFamily: {
        display: "var(--font-display)",
        sans: "var(--font-sans)",
        mono: "var(--font-mono)",
      },
      boxShadow: {
        glow: "0 0 24px var(--glow)",
        rune: "0 0 0 1px var(--line) inset, 0 0 24px var(--glow)",
      },
      animation: {
        "spin-slow": "spin 60s linear infinite",
        pulseyu: "pulseyu 2.4s ease-in-out infinite",
        rise: "rise 0.32s ease-out both",
      },
      keyframes: {
        pulseyu: {
          "0%,100%": { opacity: "0.55", filter: "drop-shadow(0 0 2px var(--yu))" },
          "50%": { opacity: "1", filter: "drop-shadow(0 0 14px var(--yu))" },
        },
        rise: {
          from: { opacity: "0", transform: "translateY(8px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
      },
    },
  },
  plugins: [],
};

export default config;
