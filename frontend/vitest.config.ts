import { defineConfig } from "vitest/config";

// Kept separate from vite.config.ts: the unit tests are pure TypeScript and
// need no React plugin, which also avoids two incompatible vite type copies.
export default defineConfig({
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
  },
});
