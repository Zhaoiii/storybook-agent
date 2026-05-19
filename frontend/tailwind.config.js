/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#1a1a2e",
        paper: "#f8f5ef",
        accent: "#ff8a5b",
        bubbleUser: "#5b8def",
        bubbleAssist: "#ffffff",
      },
    },
  },
  plugins: [],
};
