/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "BlinkMacSystemFont", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      colors: {
        pitch: {
          50: "#EEFBF5",
          100: "#D6F5E6",
          500: "#108A62",
          600: "#0B6E4F",
          700: "#08543D",
          800: "#0E3328",
          900: "#091F18",
          950: "#05120E",
        },
      },
      boxShadow: {
        card: "0 1px 2px rgba(15, 23, 42, 0.04), 0 4px 16px rgba(15, 23, 42, 0.04)",
        hero: "0 12px 36px rgba(5, 18, 14, 0.24)",
      },
    },
  },
  plugins: [],
};
