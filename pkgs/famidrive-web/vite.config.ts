// The web client for famidrive-api (#284). TanStack Start in single-page
// mode: the build is static files (dist/client), which famidrive-api
// serves from the console, with _shell.html for every route. There's no
// server of its own: everything it shows comes from /api/v1/.
//
// `npm run dev` proxies /api to a console, so the client can be worked
// on from a laptop: FAMIDRIVE_CONSOLE=https://<console>:8443 npm run dev
import { defineConfig } from "vite"
import { tanstackStart } from "@tanstack/react-start/plugin/vite"
import viteReact from "@vitejs/plugin-react"
import tailwindcss from "@tailwindcss/vite"

export default defineConfig({
  resolve: { tsconfigPaths: true },
  server: {
    proxy: process.env.FAMIDRIVE_CONSOLE
      ? { "/api": { target: process.env.FAMIDRIVE_CONSOLE, changeOrigin: true, secure: false } }
      : undefined,
  },
  plugins: [
    tailwindcss(),
    tanstackStart({ spa: { enabled: true } }),
    viteReact(),
  ],
})
