import { test as setup } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { copyFileSync } from "node:fs";
import path from "node:path";
import { EXTENSION_DIR } from "../../fixtures/extension";

// Same steps as `pnpm extension:build:chrome`, but into e2e/.output so the
// developer's apps/extension/dist is left alone.
setup("build the Chrome extension", async () => {
  setup.setTimeout(180_000);
  const appDir = path.resolve(import.meta.dirname, "../../../apps/extension");
  execFileSync(
    "pnpm",
    ["exec", "vite", "build", "--outDir", EXTENSION_DIR, "--emptyOutDir", "--logLevel", "warn"],
    { cwd: appDir, stdio: "inherit", env: { ...process.env, BUILD_TARGET: "extension" } },
  );
  copyFileSync(path.join(appDir, "manifest.chrome.json"), path.join(EXTENSION_DIR, "manifest.json"));
});
