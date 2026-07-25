/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        blush: "#E8B4B8",
        sage: "#9CAF88",
        cream: "#FBF7F2",
        muted: "#6B6560",
      },
      fontFamily: {
        // CSS variables keep quoted names intact through esbuild CSS minification.
        display: ["var(--font-display)", "serif"],
        script: ["var(--font-script)", "cursive"],
        sans: ["Inter", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
