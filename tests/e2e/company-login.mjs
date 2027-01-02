// Nhân viên vào Workspace bằng tài khoản công ty, trên Chrome thật: cookie và rào chắn của trình duyệt phải cho đi trọn vòng.
// node company-login.mjs <json: site, name, shots>. test_site.py gọi file này.
import { join } from "node:path";
import { chromium } from "./studio.mjs";

const { site, name, shots } = JSON.parse(process.argv[2]);
const browser = await chromium.launch({ channel: "chrome" });
const page = await (await browser.newContext({ ignoreHTTPSErrors: true, viewport: { width: 1000, height: 800 } })).newPage();
page.setDefaultTimeout(15000);
const troubles = [];
page.on("pageerror", (e) => troubles.push(e.message));
page.on("console", (m) => { if (/Content Security Policy/.test(m.text())) troubles.push(m.text()); });
try {
  await page.goto(`${site}/#/viec-cua-toi`);
  await page.screenshot({ path: join(shots, "dang-nhap.png") });
  await page.getByRole("link", { name: "Đăng nhập bằng tài khoản công ty" }).click();
  await page.getByRole("heading", { name: "Trang đăng nhập của công ty" }).waitFor();
  await page.getByRole("link", { name: /Tôi là/ }).click();
  await page.getByText(name, { exact: true }).first().waitFor();
  if (!page.url().endsWith("/#/viec-cua-toi")) throw new Error(`về nhầm trang: ${page.url()}`);
  await page.reload();  // phiên còn sau khi tải lại
  await page.getByText(name, { exact: true }).first().waitFor();
  const names = (await page.context().cookies()).map((c) => `${c.name} ${c.sameSite}`);
  if (names.join() !== "__Host-workspace Strict") throw new Error(`cookie còn lại: ${names}`);
  if (troubles.length) throw new Error(troubles.join("\n"));
} catch (e) {
  await page.screenshot({ path: join(shots, "hong.png") }).catch(() => {});
  console.error(e.message);
  process.exitCode = 1;
} finally {
  await browser.close();
}
