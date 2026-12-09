import { defineConfig, mergeConfig } from "vite";
import app from "../../apps/extension/vite.config";
import { e2eOverrides } from "./shared";

export default defineConfig((env) => mergeConfig(app(env), e2eOverrides));
