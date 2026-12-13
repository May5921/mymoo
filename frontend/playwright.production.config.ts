import {defineConfig,devices} from "@playwright/test";
export default defineConfig({
 testDir:"./production-tests",
 timeout:30000,
 workers:1,
 use:{baseURL:"http://may.test:4181",trace:"retain-on-failure",screenshot:"only-on-failure",launchOptions:{args:["--host-resolver-rules=MAP may.test 127.0.0.1","--no-proxy-server"]}},
 projects:[{name:"mobile",use:{...devices["Pixel 7"]}},{name:"desktop",use:{...devices["Desktop Chrome"]}}],
 webServer:[{command:"python -m tests.production_server",cwd:"..",url:"http://127.0.0.1:4181",reuseExistingServer:false,timeout:30000},{command:"python -m tests.prefix_proxy",cwd:"..",port:4182,reuseExistingServer:false,timeout:30000}]
});
