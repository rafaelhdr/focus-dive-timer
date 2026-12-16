import { defineConfig } from "vite";
import react from "@vitejs/plugin-react-swc";
import tailwindcss from "@tailwindcss/vite";
import path from "path";
// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  const isExtension = process.env.BUILD_TARGET === 'extension';

  return {
    server: {
      host: "::",
      port: 8081,
    },
    plugins: [
      react(),
      tailwindcss(),
    ].filter(Boolean),
    resolve: {
      alias: {
        "@": path.resolve(import.meta.dirname, "./src"),
      },
    },
    build: isExtension ? {
      // Extension-specific build configuration
      outDir: 'dist',
      rolldownOptions: {
        input: {
          main: path.resolve(import.meta.dirname, 'index.html'),
          offscreen: path.resolve(import.meta.dirname, "offscreen.html"),
          background: path.resolve(import.meta.dirname, "src/background/index.ts"),
        },
        output: {
          entryFileNames: (chunk) =>
            chunk.name === "background" ? "background.js" : "assets/[name].js",
          chunkFileNames: 'assets/[name].js',
          assetFileNames: 'assets/[name].[ext]',
          // Disable code splitting for extensions
          manualChunks: undefined,
        },
      },
      // Chrome MV3 needs Chrome 88+; the Firefox build (MV2) targets current
      // Firefox. Both run ES2020 natively, so no down-levelling to ES2015 is needed.
      target: 'es2020',
      // Minify (not obfuscate): both stores accept it, and AMO reviewers rebuild it
      // from source (README.md, "Build extension"). `--mode development` keeps the
      // output readable for debugging.
      minify: mode !== 'development',
      sourcemap: false,
      cssCodeSplit: false,
    } : {
      // Regular web build configuration
      outDir: 'dist',
    },
    base: isExtension ? './' : '/',
  }
});
