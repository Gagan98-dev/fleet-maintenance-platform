<<<<<<< Updated upstream
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
})
=======
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// The frontend calls "/api/..." and Vite forwards it to the backend.
// Backend default: http://127.0.0.1:8000  (Swagger UI: /docs)
// To use another address, create frontend/.env with:
//   VITE_API_TARGET=http://127.0.0.1:8001
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.VITE_API_TARGET || "http://127.0.0.1:8000";

  return {
    plugins: [react()],
    server: {
      proxy: {
        "/api": {
          target,
          changeOrigin: true,
        },
      },
    },
  };
});
>>>>>>> Stashed changes
