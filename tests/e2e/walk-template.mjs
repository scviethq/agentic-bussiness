// Tạo doanh nghiệp từ mẫu ngành, sửa khác mẫu, rồi mẫu ra bản mới. Chỉ dùng trang web, không phát hành.
// node walk-template.mjs <json: api, cookie, origin, dist, slug, templates, shots>. test_template.py gọi file này.
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { chromium, serveStudio } from "./studio.mjs";

const given = JSON.parse(process.argv[2]), { origin, slug, templates, shots } = given;
const browser = await chromium.launch({ channel: "chrome" });
const page = await (await browser.newContext({ viewport: { width: 1200, height: 900 } })).newPage();
const troubles = [];
page.setDefaultTimeout(15000);
page.on("pageerror", (e) => troubles.push(e.message));
const button = (name) => page.getByRole("button", { name, exact: true });
const link = (name) => page.getByRole("link", { name, exact: true });

try {
  await serveStudio(page, given);
  await page.goto(origin);
  await page.getByText("Tạo doanh nghiệp").first().click();
  await page.getByLabel("Tên doanh nghiệp").fill("Tạp hóa Đi Thử");
  await page.getByLabel("Tên miền con").fill(slug);
  await page.getByLabel(/^Mẫu Bán lẻ/).check();
  await page.screenshot({ path: join(shots, "tao-tu-mau.png"), fullPage: true });
  await button("Tạo doanh nghiệp").click();
  await link("Xem khác mẫu ở đâu").click();
  await page.getByText(/phần giống mẫu, 0 phần khác/).waitFor();
  console.log("đã tạo từ mẫu");

  await link("Quy tắc").click();
  await button("Sửa Khoản chi phải có chủ duyệt").click();
  await page.getByLabel("Mức ban đầu").fill("3000000");
  await button("Lưu").click();
  await button("Lưu").waitFor({ state: "detached" });
  await link("So với mẫu").click();
  await page.getByText("Mặc định: 2.000.000 → 3.000.000").waitFor();
  console.log("đã thấy chỗ khác mẫu");

  const next = JSON.parse(readFileSync(join(templates, "ban-le/1.json"), "utf8"));
  next.notes = ["Nâng mức chi phải có chủ duyệt lên 5 triệu", "Gọi đúng tên quy tắc"];
  next.doc.params.owner_from.default = 5000000;
  next.doc.rules.rule_spend.name = "Duyệt khoản chi";
  writeFileSync(join(templates, "ban-le/2.json"), JSON.stringify(next));
  await page.reload();
  const news = page.getByRole("region", { name: "Mẫu có bản 2" });
  await news.getByText("Còn 1 chỗ phải chọn.").waitFor();
  await page.screenshot({ path: join(shots, "ban-mau-moi.png"), fullPage: true });
  await news.getByLabel("Giữ của doanh nghiệp").check();
  await news.getByRole("button", { name: "Lên bản 2" }).click();
  await page.getByText(/bản 2\. .* 1 phần khác/).waitFor();
  await page.getByText("Mặc định: 5.000.000 → 3.000.000").waitFor();
  await link("Quy tắc").click();
  await page.getByText("Duyệt khoản chi").first().waitFor();
  console.log("đã lên bản mẫu mới mà giữ số của mình");
  if (troubles.length) throw new Error(`Trang báo lỗi: ${troubles.join("; ")}`);
} catch (e) {
  await page.screenshot({ path: join(shots, "hong.png"), fullPage: true }).catch(() => {});
  console.error(e.message);
  process.exitCode = 1;
} finally {
  await browser.close();
}
