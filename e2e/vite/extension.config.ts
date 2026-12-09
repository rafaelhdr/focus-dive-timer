import { defineConfig, mergeConfig } from "vite";
import app from "../../apps/extension/vite.config";
import { e2eOverrides } from "./shared";

// TODO(#23): remove alias once config is source-only (then use the app config directly).

export default defineConfig((env) => mergeConfig(app(env), e2eOverrides));
