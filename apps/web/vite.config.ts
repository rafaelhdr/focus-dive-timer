import { defineConfig } from "vite";
import react from "@vitejs/plugin-react-swc";
import tailwindcss from "@tailwindcss/vite";
import path from "path";
import { sentryVitePlugin } from "@sentry/vite-plugin";

// Source maps are only uploaded when a Sentry token is present. Delete them after
// an upload; without one, keep them (the Docker image strips them, nginx 404s them).
const sentryAuthToken = process.env.SENTRY_AUTH_TOKEN;

// https://vitejs.dev/config/
export default defineConfig(({ mode: _mode }) => ({
  build: {
    // Generate maps for Sentry, but don't reference them from the bundles.
    sourcemap: "hidden",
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
      authToken: sentryAuthToken,
      org: "focus-dive",
      project: "javascript-react",
      sourcemaps: {
        filesToDeleteAfterUpload: sentryAuthToken ? ["./dist/**/*.map"] : [],
      },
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
