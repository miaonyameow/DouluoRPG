/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        "px-bg": "rgb(var(--px-bg) / <alpha-value>)",
        "px-panel": "rgb(var(--px-panel) / <alpha-value>)",
        "px-panel-alt": "rgb(var(--px-panel-alt) / <alpha-value>)",
        "px-border": "rgb(var(--px-border) / <alpha-value>)",
        "px-highlight": "rgb(var(--px-highlight) / <alpha-value>)",
        "px-gold": "rgb(var(--px-gold) / <alpha-value>)",
        "px-gold-dim": "rgb(var(--px-gold-dim) / <alpha-value>)",
        "px-text": "rgb(var(--px-text) / <alpha-value>)",
        "px-muted": "rgb(var(--px-muted) / <alpha-value>)",
        "px-danger": "rgb(var(--px-danger) / <alpha-value>)",
        "px-ok": "rgb(var(--px-ok) / <alpha-value>)",
        "px-accent": "rgb(var(--px-accent) / <alpha-value>)",
        "ring-white": "#e5e7eb",
        "ring-yellow": "#eab308",
        "ring-purple": "#9333ea",
        "ring-black": "#3f3f46",
        "ring-red": "#dc2626",
      },
      fontFamily: {
        pixel: ['"Press Start 2P"', '"Zpix"', '"Fusion Pixel 12px Proportional zh_hans"', "monospace"],
        story: ['"Microsoft YaHei"', '"PingFang SC"', '"Noto Sans SC"', "sans-serif"],
      },
    },
  },
  plugins: [],
};
