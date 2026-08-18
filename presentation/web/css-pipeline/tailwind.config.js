/** @type {import('tailwindcss').Config} */
module.exports = {
  // This pipeline lives at presentation/web/css-pipeline/ — paths below are
  // relative to that location and point at every Jinja2 template + any
  // future HTMX partial under presentation/web/templates.
  content: [
    "../templates/**/*.html",
    "../routers/**/*.py",        // some routers build HTML fragments inline for HTMX swaps
    "../static/js/**/*.js",      // JS that toggles Tailwind classes at runtime
  ],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        // Exact match to the values previously inlined into the
        // tailwind.config CDN <script> block in base.html
        brand: {
          50: "#fdf2f2", 100: "#fde3e3", 200: "#fbc7c7",
          300: "#f79999", 400: "#f06060", 500: "#e63030",
          600: "#8B1A1A", 700: "#6e1414", 800: "#551010",
          900: "#3d0b0b", 950: "#210606",
        },
        navy: {
          50: "#eef2f7", 100: "#d5e0ed", 200: "#abbfdb",
          300: "#7296be", 400: "#3f6f9e", 500: "#1A3C5E",
          600: "#142d47", 700: "#0e1f31", 800: "#09141f",
          900: "#040a10",
        },
        gold: {
          50: "#fdf8eb", 100: "#faefd0", 200: "#f4da9e",
          300: "#edbd65", 400: "#e49f35", 500: "#C9A227",
          600: "#a07f1e", 700: "#785f16", 800: "#56440f",
          900: "#352a09",
        },
      },
      fontFamily: {
        arabic: ['"IBM Plex Sans Arabic"', '"Cairo"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "monospace"],
      },
    },
  },
  // safelist: a defensive guard, not a fix for an observed problem. Auditing
  // this codebase found status colors driven by custom CSS classes (badge-success,
  // badge-warning, ...) defined in base.html's <style> block, not by dynamically
  // assembled Tailwind utility strings — so the JIT scanner already sees everything
  // it needs to. This stays in place only to protect against future code that
  // *does* build class names with f-strings/Jinja expressions (e.g. f"bg-{color}-100"),
  // which the content scanner cannot detect since it never sees the literal string.
  safelist: [
    { pattern: /^(bg|text|border)-(brand|navy|gold|emerald|amber|red|sky|slate)-(50|100|200|300|400|500|600|700|800|900)$/ },
  ],
  plugins: [],
}
