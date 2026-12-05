// Isolated Playwright run: separate ports, database, data root and Next build folder,
// so it can run while the normal studio (ports 3000/8000) keeps working on real data.
// Run with: npx playwright test -c playwright.codex.config.ts
import {defineConfig,devices} from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
process.env.PLAYWRIGHT_BROWSERS_PATH ||= path.resolve(__dirname,"../.tools/playwright");
const root=path.resolve(__dirname,"..");
const python=path.join(root,".venv",process.platform==="win32"?"Scripts/python.exe":"bin/python");
const ffmpegBin=path.join(root,".tools","ffmpeg","ffmpeg-9.1-essentials_build","bin");
// Fake jobs, imported music and the SQLite database all live here, never in assets/ or output/.
const dataRoot=path.join(root,".playwright-data");
const database=`sqlite:///${dataRoot.replace(/\\/g,"/")}/studio.db`;
// Start each run empty. Workers load this file again, so only the main process resets.
if(!process.env.TEST_WORKER_INDEX){fs.rmSync(dataRoot,{recursive:true,force:true});fs.mkdirSync(dataRoot,{recursive:true});}
export default defineConfig({
  testDir:"./e2e",fullyParallel:false,workers:1,timeout:60000,
  expect:{timeout:15000},reporter:"list",
  use:{baseURL:"http://localhost:13300",trace:"retain-on-failure",...devices["Desktop Chrome"],channel:"chromium"},
  webServer:[
    {command:`"${python}" -m uvicorn app.main:app --host 127.0.0.1 --port 18321`,cwd:path.join(root,"fast_api"),
     env:{VIDEO_UI_FAKE_PIPELINE:"1",FAKE_STEP_DELAY:"0.18",APP_ENV:"test",WEB_HOST:"127.0.0.1",
       AUTH_DEV_QUICKLOGIN_ENABLED:"true",AUTH_COOKIE_SECURE:"false",AUTH_ALLOW_INSECURE_COOKIE:"true",
        WEB_ORIGINS:"http://localhost:13300",VIDEO_MAKER_ROOT:dataRoot,DATABASE_URL:database,
        PATH:[ffmpegBin,process.env.PATH].filter(Boolean).join(path.delimiter)},
     url:"http://127.0.0.1:18321/api/health",timeout:60000,reuseExistingServer:false},
    // Next 16 allows one `next dev` per project folder, so this run uses a production build instead.
    {command:"npm run build && npx next start --hostname localhost --port 13300",env:{NEXT_PUBLIC_DEV_QUICKLOGIN_ENABLED:"true",API_URL:"http://127.0.0.1:18321",NEXT_DIST_DIR:".next-playwright"},
     url:"http://localhost:13300",timeout:300000,reuseExistingServer:false},
  ],
});
