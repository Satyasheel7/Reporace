import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0A0C10",
        "bg-elevated": "#12151B",
        border: "#1F242C",
        "text-primary": "#E6E8EB",
        "text-muted": "#8B92A0",
        skeptic: "#FF5D5D",
        optimist: "#3DDC84",
        judge: "#A78BFA",
        shipit: "#3DDC84",
        fixfirst: "#F5A623",
        rewrite: "#FF5D5D",
      },
      fontFamily: {
        sans: ["var(--font-sans)"],
        mono: ["var(--font-mono)"],
      },
    },
  },
  plugins: [],
};

export default config;