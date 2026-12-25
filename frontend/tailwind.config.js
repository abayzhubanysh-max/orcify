/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Segoe UI", "system-ui", "-apple-system", "Roboto", "sans-serif"],
        mono: ["Cascadia Code", "Consolas", "ui-monospace", "monospace"],
      },
      colors: {
        ink: { DEFAULT: "rgb(var(--text) / <alpha-value>)", soft: "rgb(var(--soft) / <alpha-value>)", mute: "rgb(var(--muted) / <alpha-value>)" },
        paper: { DEFAULT: "var(--paper)", card: "var(--card)", line: "var(--line)", col: "var(--column)" },
        brand: { DEFAULT: "rgb(var(--primary) / <alpha-value>)", hover: "var(--hover)", soft: "var(--wash)" },
        local: { DEFAULT: "rgb(var(--green) / <alpha-value>)", soft: "var(--success)" },
        warn: { DEFAULT: "rgb(var(--amber) / <alpha-value>)", soft: "var(--warning)" },
        fail: { DEFAULT: "rgb(var(--red) / <alpha-value>)", soft: "var(--danger)" },
        // Графиктердің категориялық слоттары (dataviz: validate_palette.js тексерген, light).
        series: { 1: "#2a78d6", 2: "#eb6834" },
        // Агенттер «салатын» бөлектеу жақтауы (дизайн редакторларындағыдай).
        select: "rgb(var(--primary) / <alpha-value>)",
      },
      boxShadow: {
        card: "0 0 0 1px var(--line), 0 3px 10px rgba(21,38,80,.04)",
        raised: "0 8px 12px rgba(9,30,66,.15), 0 0 1px rgba(9,30,66,.31)",
      },
      keyframes: {
        caret: { "0%,100%": { opacity: "1" }, "50%": { opacity: "0" } },
        "fade-up": { from: { opacity: "0", transform: "translateY(6px)" }, to: { opacity: "1", transform: "none" } },
        dash: { to: { strokeDashoffset: "-20" } },
      },
      animation: {
        caret: "caret 0.9s step-end infinite",
        "fade-up": "fade-up 0.25s ease-out both",
        dash: "dash 0.8s linear infinite",
      },
    },
  },
  plugins: [],
};
