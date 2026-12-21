/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#f4f5f7",
        ink: "#17202b",
        muted: "#5c6877",
        line: "#e2e6eb",
        accent: { DEFAULT: "#245b66", soft: "#dcebed", dark: "#1a434c" },
        good: "#24734d",
        warn: "#8a5a00",
        bad: "#a43b3b",
        header: "#172b32",
      },
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "sans-serif"] },
    },
  },
  plugins: [],
};
