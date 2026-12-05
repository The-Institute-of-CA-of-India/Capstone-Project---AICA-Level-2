import { defineConfig } from "vitest/config";
import { resolve } from "node:path";

export default defineConfig({
  define: { __BUILD_ID__: JSON.stringify("test") },
  resolve: {
    alias: {
      "@shared": resolve(__dirname, "src/shared"),
      "@crypto": resolve(__dirname, "src/crypto"),
      "@storage": resolve(__dirname, "src/storage"),
      "@analyzer": resolve(__dirname, "src/analyzer"),
    },
  },
  test: {
    environment: "node",
    include: ["tests/**/*.test.ts"],
    globals: false,
  },
});
