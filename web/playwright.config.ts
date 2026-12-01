import {defineConfig,devices} from "@playwright/test";
import path from "node:path";
process.env.PLAYWRIGHT_BROWSERS_PATH ||= path.resolve(__dirname,"../.tools/playwright");
const root=path.resolve(__dirname,"..");
const python=path.join(root,".venv",process.platform==="win32"?"Scripts/python.exe":"bin/python");
export default defineConfig({
  testDir:"./e2e",fullyParallel:false,workers:1,timeout:60000,
  expect:{timeout:15000},reporter:"list",
  use:{baseURL:"http://localhost:3000",trace:"retain-on-failure",...devices["Desktop Chrome"],channel:"chromium"},
  webServer:[
    {command:`"${python}" -m uvicorn app.main:app --host 127.0.0.1 --port 8000`,cwd:path.join(root,"fast_api"),
     env:{VIDEO_UI_FAKE_PIPELINE:"1",FAKE_STEP_DELAY:"0.18"},url:"http://127.0.0.1:8000/api/health",timeout:60000,reuseExistingServer:!process.env.CI},
    {command:"npm run dev -- --hostname localhost --port 3000",url:"http://localhost:3000",timeout:120000,reuseExistingServer:!process.env.CI},
  ],
});
