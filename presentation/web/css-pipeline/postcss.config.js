module.exports = {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
    // cssnano only runs for the production minified output; the Tailwind CLI's
    // own --minify flag already handles this, but keeping cssnano here means
    // `postcss -i ... -o ...` works standalone too (e.g. from an editor task runner).
    ...(process.env.NODE_ENV === "production" ? { cssnano: {} } : {}),
  },
}
