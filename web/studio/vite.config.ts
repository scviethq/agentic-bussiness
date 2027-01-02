import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // Trang xem trước vẽ bằng chính các khối của Workspace, dùng chung một bản React.
  resolve: { dedupe: ["react", "react-dom"] },
  server: {
    fs: { allow: ["..", "../../schemas"] }, // schemas: dữ liệu mẫu cho bài kiểm tra
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8100" },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/setupTests.ts"],
  },
});
