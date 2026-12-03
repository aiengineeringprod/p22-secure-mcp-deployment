import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API listens on 8000 inside Compose and on 8222 natively. changeOrigin keeps the Host header
// aligned with the API's allowlist, so the proxy works without weakening the DNS-rebinding check.
const target = process.env.P22_API_URL || "http://127.0.0.1:8222";
const proxy = Object.fromEntries(
  ["/api", "/health", "/openapi.json", "/docs", "/metrics", "/mcp", "/.well-known"].map((path) => [
    path,
    { target, changeOrigin: true },
  ]),
);

export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
});
