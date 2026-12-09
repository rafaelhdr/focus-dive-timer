import { defineConfig } from "vite";
import react from "@vitejs/plugin-react-swc";
import tailwindcss from "@tailwindcss/vite";
import path from "path";
import { sentryVitePlugin } from "@sentry/vite-plugin";

// https://vitejs.dev/config/
export default defineConfig(({ mode: _mode }) => ({
  build: {
    sourcemap: true, // Source map generation must be turned on
  },
  server: {
    host: "::",
    allowedHosts: ['staging.focusdive.app', 'focusdive.app'],
    port: 8080,
  },
  plugins: [
    react(),
    tailwindcss(),
    sentryVitePlugin({
      authToken: process.env.SENTRY_AUTH_TOKEN,
      org: "focus-dive",
      project: "javascript-react",
    }),
  ].filter(Boolean),
  test: {
    environment: "node",
  },
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
    },
  },
}));
