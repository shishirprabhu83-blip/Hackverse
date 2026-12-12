/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      fontFamily: {
        sans: ["Plus Jakarta Sans", "Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
      colors: {
        pearl: "#F8F9FB",
        silver: "#E9EDF1",
        mist: "#DDE3E9",
        cloud: "#F1F3F6",
        graphite: "#343A40",
        icecyan: "#B8E8F2",
        lavender: "#D5C9F5",
        periwinkle: "#C8D5F2",
        blush: "#F2D5E5",
        champagne: "#EBDCC4",
        opal: "#C7E3EE",
        pearlviolet: "#E3D9F4",
        ink: {
          DEFAULT: "#20252B",
          secondary: "#737D89",
          muted: "#A0A8B2",
        },
        status: {
          success: "#49A995",
          warning: "#D6A45C",
          error: "#D77983",
          info: "#83B8D1",
        },
      },
      borderRadius: {
        "2xl": "1rem",
        "3xl": "1.5rem",
      },
      boxShadow: {
        glass: "0 10px 40px -12px rgba(32, 37, 43, 0.08), 0 1px 3px rgba(32, 37, 43, 0.04)",
        "glass-hover": "0 18px 48px -12px rgba(100, 118, 150, 0.16), 0 2px 6px rgba(32, 37, 43, 0.05)",
        "glass-dark": "0 14px 44px -12px rgba(0, 0, 0, 0.55), inset 0 1px 0 rgba(255,255,255,0.06)",
      },
    },
  },
  plugins: [],
};
