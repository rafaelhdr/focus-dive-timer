import { defineConfig } from "vite";
import react from "@vitejs/plugin-react-swc";
import path from "path";
import { sentryVitePlugin } from "@sentry/vite-plugin";

// https://vitejs.dev/config/
export default defineConfig(({ mode: _mode }) => ({
  build: {
    // Generate maps for Sentry, but don't reference them from the bundles.
    // They are deleted after upload and never shipped (see nginx.conf / Dockerfile).
    sourcemap: "hidden",
  },
  server: {
    host: "::",
    allowedHosts: ['staging.focusdive.app', 'focusdive.app'],
    port: 8080,
  },
  plugins: [
    react(),
    sentryVitePlugin({
      authToken: process.env.SENTRY_AUTH_TOKEN,
      org: "focus-dive",
      project: "javascript-react",
      sourcemaps: {
        filesToDeleteAfterUpload: ["./dist/**/*.map"],
      },
    }),
  ].filter(Boolean),
  test: {
    environment: "node",
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
}));
