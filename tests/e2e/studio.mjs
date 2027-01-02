// Mở trang Studio đã build, còn API là trung tâm thật. walk.mjs và walk-template.mjs dùng chung.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { extname, join } from "node:path";

export const { chromium } = createRequire(new URL("../../web/studio/package.json", import.meta.url))("playwright-core");
const TYPE = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".woff": "font/woff" };

export async function serveStudio(page, { api, cookie, origin, dist }) {
  await page.route(`${origin}/**`, async (route) => {
    const q = route.request(), path = new URL(q.url()).pathname;
    if (!path.startsWith("/api/")) {
      const file = path === "/" ? "/index.html" : path;
      return route.fulfill({ body: readFileSync(join(dist, file)), contentType: TYPE[extname(file)] });
    }
    if (q.method() === "PATCH") await new Promise((r) => setTimeout(r, 300)); // mạng thật không trả lời ngay: bấm nhanh giữa hai lần lưu phải vẫn đúng
    const r = await fetch(api + path, { method: q.method(), body: q.postData() ?? undefined, headers: { "Content-Type": "application/json", Origin: origin, Cookie: cookie } });
    return route.fulfill({ status: r.status, body: await r.text(), contentType: "application/json" });
  });
}
