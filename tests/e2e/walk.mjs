// Đi trọn đường của BA chỉ bằng trang web: tạo doanh nghiệp, khai vai trò, màn hình, phát hành, rồi vào Workspace xem.
// node walk.mjs <json: api, cookie, origin, dist, slug, password, shots>. test_walk.py gọi file này.
import { createHmac } from "node:crypto";
import { join } from "node:path";
import { chromium, serveStudio } from "./studio.mjs";

const { origin, slug, password, shots } = JSON.parse(process.argv[2]);

function code(secret, at = Date.now()) {
  const bits = [...secret.replace(/[\s=]/g, "")].map((c) => "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(c).toString(2).padStart(5, "0")).join("");
  const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)));
  const step = Buffer.alloc(8);
  step.writeBigUInt64BE(BigInt(Math.floor(at / 30000)));
  const h = createHmac("sha1", key).update(step).digest(), o = h[19] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1e6).padStart(6, "0");
}

const browser = await chromium.launch({ channel: "chrome" });
const troubles = [];
let calls = []; // các lần gọi máy chủ của trang đang mở, để biết vì sao khi hỏng
let page;
async function open() {
  page = await (await browser.newContext({ viewport: { width: 1200, height: 900 } })).newPage();
  page.setDefaultTimeout(15000);
  page.on("pageerror", (e) => troubles.push(e.message));
  page.on("dialog", (d) => { troubles.push(d.message()); void d.dismiss(); }); // trang báo lưu hỏng bằng hộp thoại: không nghe thì nó tự tắt, bài vẫn đi tiếp
  calls = [];
  const log = calls, path = (r) => `${r.method()} ${new URL(r.url()).pathname}`.replace(/(dat-mat-khau|password)\/.*/, "$1/…");
  page.on("request", (r) => r.url().includes("/api/") && log.push({ r, at: Date.now(), said: "chưa trả lời" }));
  const done = (r, said) => { const c = log.find((x) => x.r === r); if (c) c.said = `${said} sau ${Date.now() - c.at} ms`; };
  page.on("requestfinished", async (r) => done(r, (await r.response())?.status()));
  page.on("requestfailed", (r) => done(r, r.failure()?.errorText));
  page.why = () => log.slice(-12).map((c) => `  ${path(c.r)}: ${c.said}`).join("\n");
  return page;
}
const button = (name, exact = true) => page.getByRole("button", { name, exact });
const pick = (label, option) => page.getByRole("combobox", { name: label }).selectOption(option);
// Nút đổi chữ ngay khi bấm, nên bài này làm tiếp lúc còn đang lưu, như một người bấm nhanh.
const save = async () => { await button("Lưu").click(); await button("Lưu").waitFor({ state: "detached" }); };
const step = (x) => console.log(x);

try {
  // ---- Studio: trang đã build, còn API là trung tâm thật
  await open();
  await serveStudio(page, JSON.parse(process.argv[2]));
  await page.goto(origin);
  await page.getByText("Tạo doanh nghiệp").first().click();
  await page.getByLabel("Tên doanh nghiệp").fill("Công ty Đi Thử");
  await page.getByLabel("Tên miền con").fill(slug);
  await page.getByLabel("Bán buôn", { exact: true }).check();
  await page.getByLabel("Bán hàng", { exact: true }).check();
  await page.getByLabel("Kế toán", { exact: true }).check();
  await button("Tạo doanh nghiệp").click();
  await page.getByRole("link", { name: "Sửa trên trang" }).click();
  step("đã tạo doanh nghiệp");

  await button("Thêm đơn vị dưới Công ty Đi Thử").click();
  await page.getByLabel("Tên", { exact: true }).fill("Phòng Kinh doanh");
  await save();

  await page.getByRole("link", { name: "Vai trò" }).click();
  for (const [label, inside] of [["Nhân viên kinh doanh", "Kinh doanh"], ["Kế toán trưởng", "Kế toán"]]) {
    await pick("Mẫu vai trò", { label });
    await button("Thêm vai trò").click();
    const known = page.getByLabel("Trong Phần mềm chính, vai trò này tên là").or(page.getByLabel("Hoặc thêm vai trò khác"));
    await known.fill(inside);
    await save();
  }
  step("đã khai vai trò");

  await page.getByRole("link", { name: "Kết nối" }).click();
  for (const x of ["Đơn bán của BAN-01", "Chỉ tiêu bán hàng của BAN-01", "Dòng sao kê ngân hàng của KT-01", "Phiếu thu của KT-01"]) {
    await button(`Khai ${x}`).click();
    await save();
  }
  step("đã khai số liệu lấy ở đâu");

  await page.getByRole("link", { name: "Màn hình", exact: true }).click();
  await pick(/^Vai trò/, { label: "Nhân viên kinh doanh" });
  await pick("Màn hình thêm vào menu", { label: "Đơn của tôi" });
  await button("Thêm vào menu").click();
  await page.getByText(/^MAU|^SO|\d{2}\/\d{2}\/\d{4}/).first().waitFor(); // xem trước tự mở, có số liệu mẫu
  await button("Màn hình mới").click();
  await page.getByLabel("Tên màn hình").fill("Doanh số của tôi");
  await pick(/^Dữ liệu/, { label: "Bán hàng BAN-01: Kết quả của tôi theo từng tuần trong tháng" });
  await pick(/^Vẽ thành/, { label: "Biểu đồ" });
  await button("Thêm khối").click();
  await page.getByLabel("Tiêu đề khối").fill("Theo tuần");
  await save();
  await pick("Màn hình thêm vào menu", { label: "Doanh số của tôi" });
  await button("Thêm vào menu").click();
  await pick("Khối thêm vào trang chủ", { label: "Doanh số của tôi › Theo tuần" });
  await button("Thêm vào trang chủ").click();
  await button("Bỏ Doanh số của tôi › Theo tuần khỏi trang chủ").waitFor();
  await pick(/^Vai trò/, { label: "Kế toán trưởng" });
  await pick("Màn hình thêm vào menu", { label: "So khớp tiền về" });
  await button("Thêm vào menu").click();
  await button("Sửa So khớp tiền về trong menu").waitFor();
  await page.screenshot({ path: join(shots, "studio.png"), fullPage: true });
  step("đã khai màn hình");

  await page.getByRole("link", { name: "Quy tắc", exact: true }).click();
  await button("Thêm con số").click();
  await page.getByLabel("Tên", { exact: true }).fill("Mức chiết khấu tự duyệt");
  await page.getByLabel("Mức ban đầu").fill("5");
  await save();
  await page.getByText("Mức chiết khấu tự duyệt: 5%").waitFor(); // hỏi về con số đã thấy trên trang
  await button("Trợ lý").click();
  const helper = page.getByRole("complementary", { name: "Trợ lý thiết kế" });
  await helper.getByLabel("Bạn muốn đổi gì?").fill("Cho nhân viên tự duyệt chiết khấu tới 6%");
  await helper.getByRole("button", { name: "Gửi" }).click();
  await helper.getByText("Mặc định: 5 → 6").waitFor();
  await page.getByText("Mức chiết khấu tự duyệt: 5%").waitFor(); // chưa nhận thì bản nháp còn nguyên
  await page.screenshot({ path: join(shots, "tro-ly.png") });
  await helper.getByRole("button", { name: "Nhận", exact: true }).click();
  await page.getByText("Mức chiết khấu tự duyệt: 6%").waitFor();
  await helper.getByRole("button", { name: "Đóng" }).click();
  step("đã đổi thẩm quyền bằng một câu nói");

  await page.getByRole("link", { name: /^← / }).click();
  await button("Phát hành").click();
  await page.getByRole("button", { name: "Mời quản trị" }).waitFor({ timeout: 280000 });
  await page.getByLabel("Tên quản trị").fill("Chị Thu");
  await page.getByLabel("Email quản trị").last().fill("thu@example.vn");
  await button("Mời quản trị").click();
  const invite = await page.getByLabel("Đường dẫn mời").inputValue();
  step("đã phát hành và mời quản trị");

  // ---- Workspace: bản chạy thật, qua đúng cổng vào của nó
  const enter = async (link) => {
    await open();
    await page.goto(link);
    await page.getByLabel("Mật khẩu mới").fill(password);
    await page.getByLabel("Gõ lại mật khẩu").fill(password);
    await button("Lưu và đăng nhập").click();
  };
  await enter(invite);
  await page.locator(".secret").waitFor({ state: "attached" });
  await page.locator("input.code").fill(code(await page.locator(".secret").textContent()));
  await page.locator("form button.primary").click();
  const root = new URL(invite).origin;
  const add = async (name, role) => {
    await page.goto(`${root}/#/nguoi-dung`);
    await button("Thêm người").click();
    await page.getByLabel("Tên", { exact: true }).fill(name);
    await page.getByLabel("Email", { exact: true }).fill(role === "Kế toán trưởng" ? "ke-toan@example.vn" : "lan@example.vn");
    await page.getByLabel(/^Tài khoản thử/).check();
    await button("Thêm vai trò").click();
    await page.getByRole("combobox", { name: "Vai trò" }).selectOption({ label: role });
    await page.getByRole("combobox", { name: "Đơn vị" }).selectOption({ label: "Phòng Kinh doanh" });
    await button("Thêm").click();
    const link = await page.getByLabel("Đường dẫn đặt mật khẩu").inputValue();
    await button("Đóng").click();
    return link;
  };
  const lan = await add("Lan", "Nhân viên kinh doanh"), ketoan = await add("Kế toán", "Kế toán trưởng");
  step("đã thêm hai người");

  await enter(lan);
  await page.getByRole("heading", { name: "Theo tuần" }).waitFor(); // khối tự khai nằm ở trang chủ
  await page.screenshot({ path: join(shots, "trang-chu.png"), fullPage: true });
  await page.getByRole("navigation", { name: "Menu" }).getByRole("link", { name: "Đơn của tôi" }).click();
  await button("Kỳ trước").click(); // mấy ngày đầu tháng có khi chưa có đơn mẫu nào, tháng trước thì luôn có
  await page.getByRole("cell").first().waitFor();
  await enter(ketoan);
  await page.getByRole("navigation", { name: "Menu" }).getByRole("link", { name: "So khớp tiền về" }).click();
  await page.getByText(/dòng cần xem|dòng đều khớp/).waitFor();
  await page.screenshot({ path: join(shots, "so-khop.png"), fullPage: true });
  step("hai người thấy đúng màn hình đã khai");
  if (troubles.length) throw new Error(`Trang báo lỗi: ${troubles.join("; ")}`);
} catch (e) {
  await page?.screenshot({ path: join(shots, "hong.png"), fullPage: true }).catch(() => {});
  console.error(e.message);
  console.error(`Trang ${page?.url().replace(/dat-mat-khau.*/, "dat-mat-khau/…")} đang hiện:\n${(await page?.locator("body").innerText().catch(() => ""))?.slice(0, 1500)}\nCác lần gọi máy chủ gần nhất:\n${page?.why()}`);
  process.exitCode = 1;
} finally {
  await browser.close();
}
