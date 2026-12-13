import {defineConfig,devices} from "@playwright/test";
export default defineConfig({
 testDir:"./e2e",
 timeout:30000,
 fullyParallel:false,
 use:{baseURL:"http://127.0.0.1:4173",trace:"retain-on-failure",screenshot:"only-on-failure"},
 projects:[{name:"mobile",use:{...devices["Pixel 7"]}},{name:"desktop",use:{...devices["Desktop Chrome"]}}],
 webServer:{command:"npm run dev -- --host 127.0.0.1 --port 4173 --strictPort",url:"http://127.0.0.1:4173",reuseExistingServer:!process.env.CI,timeout:30000}
});
