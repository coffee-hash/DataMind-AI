import { defineConfig } from "eslint/config";
import next from "eslint-config-next/core-web-vitals";

export default defineConfig([
  ...next,
  {
    files: ["**/*.{js,jsx,mjs}"],
    rules: { "no-undef": "error", "no-unused-vars": "error" },
  },
]);
