import {defineConfig} from "vite";
export default defineConfig({base:"./",build:{target:"es2020"},server:{proxy:{"/api":"http://127.0.0.1:8765"}}});
