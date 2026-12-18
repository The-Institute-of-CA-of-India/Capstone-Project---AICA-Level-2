import type { Config } from "tailwindcss";
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: { 50: "#effcf9", 100: "#c8f5ec", 500: "#0d9488", 600: "#0f766e", 700: "#115e59", 900: "#0b2f2c" },
        ink: "#0b1220",
      },
      boxShadow: { card: "0 1px 2px rgba(16,24,40,.06), 0 4px 16px rgba(16,24,40,.06)" },
    },
  },
  plugins: [],
};
export default config;
