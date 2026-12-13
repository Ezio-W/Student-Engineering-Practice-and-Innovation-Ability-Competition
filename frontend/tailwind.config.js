/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        slatebg: "#0b1120",
        panelbg: "#111827",
      },
    },
  },
  plugins: [],
};
