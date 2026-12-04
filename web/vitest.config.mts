import {defineConfig} from "vitest/config";
import {fileURLToPath} from "node:url";
export default defineConfig({
  resolve:{alias:{"@":fileURLToPath(new URL("./", import.meta.url))}},
  test:{environment:"jsdom", globals:true, setupFiles:["./tests/setup.ts"], include:["tests/**/*.test.{ts,tsx}"],
    // Rendering the whole creation form takes over 5 s when every test file runs at once.
    testTimeout:20000},
});
