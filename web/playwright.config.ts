import {defineConfig,devices} from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

process.env.PLAYWRIGHT_BROWSERS_PATH ||= path.resolve(__dirname,"../.tools/playwright");
const root=path.resolve(__dirname,"..");
const python=path.join(root,".venv",process.platform==="win32"?"Scripts/python.exe":"bin/python");
const runId=process.pid;
const apiPort=Number(process.env.PLAYWRIGHT_API_PORT || 18421);
const webPort=Number(process.env.PLAYWRIGHT_WEB_PORT || 13400);
const dataRoot=path.join(root,".playwright-data-e2e-" + runId);
const database="sqlite:///" + dataRoot.replace(/\\/g,"/") + "/studio.db";
const distDir=process.env.PLAYWRIGHT_DIST_DIR || ".next-playwright-e2e-" + runId;
fs.mkdirSync(dataRoot,{recursive:true});

export default defineConfig({
  testDir:"./e2e",fullyParallel:false,workers:1,timeout:60000,
  expect:{timeout:15000},reporter:"list",
  use:{baseURL:"http://localhost:" + webPort,trace:"retain-on-failure",...devices["Desktop Chrome"],channel:"chromium"},
  webServer:[
    {command:"\"" + python + "\" -m uvicorn assistant_proxy_server:app --app-dir tests/fixtures --no-access-log --host 127.0.0.1 --port " + apiPort,cwd:path.join(root,"fast_api"),
     env:{VIDEO_UI_FAKE_PIPELINE:"1",FAKE_STEP_DELAY:"0.18",APP_ENV:"test",WEB_HOST:"127.0.0.1",
       PATH:path.join(root,".tools","ffmpeg","ffmpeg-9.1-essentials_build","bin")+path.delimiter+(process.env.PATH??""),
       AUTH_DEV_QUICKLOGIN_ENABLED:"true",AUTH_COOKIE_SECURE:"false",AUTH_ALLOW_INSECURE_COOKIE:"true",
       WEB_ORIGINS:"http://localhost:" + webPort,VIDEO_MAKER_ROOT:dataRoot,DATABASE_URL:database},
     url:"http://127.0.0.1:" + apiPort + "/api/health",timeout:180000,reuseExistingServer:false},
    {command:"npm run build && npx next start --hostname localhost --port " + webPort,
     env:{NEXT_PUBLIC_DEV_QUICKLOGIN_ENABLED:"true",API_URL:"http://127.0.0.1:" + apiPort,NEXT_DIST_DIR:distDir},
     url:"http://localhost:" + webPort,timeout:300000,reuseExistingServer:false},
  ],
});
