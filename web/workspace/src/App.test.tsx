import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";
import { App } from "./App";
import { BOSS, LAN, MENU, PEOPLE, data, mockFetch, type Route } from "./testing";

beforeEach(() => { window.location.hash = ""; document.title = "Minh Phát"; });

const signedIn = (more: Route[] = [], me = LAN): Route[] => [...more, { path: "/api/me", body: me }, { path: "/api/me/menu", body: MENU },
  { path: /view_kpi\/blocks\/revenue/, body: data([{ actual: 150_000_000, target: 300_000_000 }]) }];

test("đăng nhập rồi thấy trang chủ và menu của mình", async () => {
  mockFetch([{ path: "/api/me", status: 401, body: { detail: "Hãy đăng nhập" } }, { method: "POST", path: "/api/login", body: LAN }, ...signedIn().slice(1)]);
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Minh Phát" })).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Email"), "lan@example.vn");
  await userEvent.type(screen.getByLabelText("Mật khẩu"), "mat-khau-thu-dai");
  await userEvent.click(screen.getByRole("button", { name: "Đăng nhập" }));
  expect(await screen.findByText("150.000.000 ₫")).toBeInTheDocument();
  expect(screen.getByText("Đạt 50% của 300.000.000 ₫")).toBeInTheDocument();
  const menu = screen.getByRole("navigation", { name: "Menu" });
  expect(within(menu).getAllByRole("link").map((a) => a.textContent)).toEqual(["Trang chủ", "Hỏi AI", "Việc của tôi", "Hộp duyệt", "Lịch thăm đại lý", "Tra tồn kho", "KPI của tôi"]);
  expect(screen.queryByText(/số mẫu/i)).toBeNull();
});

test("quản trị cài bước hai lần đầu", async () => {
  const { calls } = mockFetch([{ path: "/api/me", body: { ...BOSS, next: "setup" } },
    { method: "POST", path: "/api/second-step/setup", body: { secret: "ABCDEFGH", held: "giu-ho", qr: ["101", "010", "111"] } },
    { method: "POST", path: "/api/second-step", body: BOSS }, { path: "/api/me/menu", body: { ...MENU, menu: [], home: [] } }]);
  render(<App />);
  expect(await screen.findByRole("img", { name: /Mã QR/ })).toBeInTheDocument();
  expect(screen.getByText("ABCD EFGH")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Mã 6 số"), "123 456");
  await userEvent.click(screen.getByRole("button", { name: "Tiếp tục" }));
  expect(await screen.findByText(/chưa giữ vai trò nào/)).toBeInTheDocument();
  expect(calls.find((c) => c.path === "/api/second-step")!.body).toEqual({ code: "123456", held: "giu-ho" });
});

test("mở đường dẫn đặt mật khẩu thì chưa gọi máy chủ, xong thì bỏ mã khỏi địa chỉ", async () => {
  window.location.hash = "#/dat-mat-khau/ma-bi-mat";
  const { calls } = mockFetch([{ method: "POST", path: "/api/password", body: LAN }, ...signedIn()]);
  render(<App />);
  expect(calls).toEqual([]);
  await userEvent.type(screen.getByLabelText("Mật khẩu mới"), "mat-khau-thu-dai");
  await userEvent.type(screen.getByLabelText("Gõ lại mật khẩu"), "mat-khau-thu-dai");
  await userEvent.click(screen.getByRole("button", { name: "Lưu và đăng nhập" }));
  expect(await screen.findByText("Chào Lan")).toBeInTheDocument();
  expect(window.location.hash).toBe("#/");
});

test("hết phiên giữa chừng thì về trang đăng nhập", async () => {
  mockFetch([{ path: /blocks/, status: 401, body: { detail: "Hãy đăng nhập" } }, ...signedIn()]);
  render(<App />);
  expect(await screen.findByText("Phiên đã hết, hãy đăng nhập lại.")).toBeInTheDocument();
});

test("tra nhanh: gõ xong mới tải, khối chưa làm thì nói rõ", async () => {
  window.location.hash = "#/v/view_stock";
  const { calls } = mockFetch(signedIn([{ path: /view_stock/, body: data([{ product_name: "Bơm A", available: 4 }, { product_name: "Bơm B", available: 1200 }], { notes: ["Chưa nạp file X"] }) }]));
  render(<App />);
  expect(await screen.findByText(/Gõ vào ô tìm/)).toBeInTheDocument();
  expect(screen.getByText("Phần này sẽ có ở bản sau.")).toBeInTheDocument();
  expect(calls.some((c) => c.path.includes("view_stock"))).toBe(false);
  await userEvent.type(screen.getByLabelText("Mã hoặc tên hàng"), "bơm");
  expect(await screen.findByText("Bơm A")).toBeInTheDocument();
  expect(calls.filter((c) => c.path.includes("view_stock")).map((c) => decodeURIComponent(c.path.split("filters=")[1]))).toEqual(['{"q":"bơm"}']);
  expect(screen.getByText("1.204")).toBeInTheDocument(); // dòng tổng
  expect(screen.getByText("Chưa nạp file X")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Bán được" }));
  expect(screen.getAllByRole("row").slice(1, 3).map((r) => r.textContent)).toEqual(["Bơm B1.200", "Bơm A4"]);
});

test("còn dòng chưa tải thì không hiện tổng", async () => {
  window.location.hash = "#/v/view_stock";
  mockFetch(signedIn([{ path: /view_stock/, body: data([{ product_name: "Bơm A", available: 4 }], { more: true }) }]));
  render(<App />);
  await userEvent.type(await screen.findByLabelText("Mã hoặc tên hàng"), "a");
  expect(await screen.findByText(/Còn nhiều dòng hơn/)).toBeInTheDocument();
  expect(screen.queryByText("Tổng")).toBeNull();
});

test("lịch hiện đủ ngày trong tuần, bấm sang tuần sau", async () => {
  window.location.hash = "#/v/view_visits";
  const { calls } = mockFetch(signedIn([{ path: /view_visits/, body: data([
    { customer_name: "Đại lý Một", start_at: "2026-12-30T18:30:00Z", end_at: "2026-12-30T19:00:00Z", status: "done" }]) }]));
  render(<App />);
  const event = await screen.findByText("Đại lý Một");
  expect(event.closest("li")).toHaveTextContent("Thứ năm 31/12"); // 18:30 giờ quốc tế là 1:30 hôm sau ở Việt Nam
  expect(event.closest("li")).toHaveTextContent("01:30–02:00");
  expect(event.closest("ol")!.children).toHaveLength(7);
  await userEvent.click(screen.getByRole("button", { name: "Kỳ sau" }));
  await waitFor(() => expect(decodeURIComponent(calls.at(-1)!.path)).toContain('["2027-01-04","2027-01-10"]'));
});

test("biểu đồ có chỉ tiêu, có bảng số và nói lý do khi không có số", async () => {
  window.location.hash = "#/v/view_kpi";
  mockFetch(signedIn([{ path: /by_week/, body: data([{ week: "2026-12-01", actual: 40e6, target: 60e6 }, { week: "2026-12-07", actual: null, target: 60e6 }]) },
    { path: /revenue/, body: data([], { reason: "Chưa có kết nối tới Odoo" }) }]));
  render(<App />);
  expect(await screen.findByRole("img", { name: "01/12. Doanh số: 40.000.000 ₫. Chỉ tiêu: 60.000.000 ₫" })).toBeInTheDocument();
  expect(screen.getByRole("img", { name: /07\/12. Doanh số: –/ })).toBeInTheDocument();
  expect(screen.getByText("Mức chỉ tiêu")).toBeInTheDocument();
  expect(screen.getByText("Chưa có kết nối tới Odoo")).toBeInTheDocument();
});

test("tài khoản thử luôn thấy dòng báo số mẫu", async () => {
  mockFetch([{ path: "/api/me/menu", body: { ...MENU, sample: true } }, ...signedIn()]);
  render(<App />);
  expect(await screen.findByRole("note")).toHaveTextContent("số mẫu");
});

test("người thường không mở được trang Người dùng", async () => {
  window.location.hash = "#/nguoi-dung";
  const { calls } = mockFetch(signedIn());
  render(<App />);
  expect(await screen.findByText("Bạn không có trang này.")).toBeInTheDocument();
  expect(calls.some((c) => c.path === "/api/people")).toBe(false);
});

test("quản trị thêm người, giao vai trò, nhận đường dẫn", async () => {
  window.location.hash = "#/nguoi-dung";
  const { calls } = mockFetch(signedIn([{ path: "/api/people", body: PEOPLE }, { method: "POST", path: "/api/people", status: 201, body: { token: "tok" } }], BOSS));
  render(<App />);
  expect(await screen.findByText("Nhân viên kinh doanh, Phòng Kinh doanh")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Thêm người" }));
  const form = screen.getByRole("form", { name: "Thêm người" });
  await userEvent.type(within(form).getByLabelText("Tên"), "Nam");
  await userEvent.type(within(form).getByLabelText("Email"), "nam@example.vn");
  await userEvent.click(within(form).getByLabelText(/Tài khoản thử/));
  await userEvent.click(within(form).getByRole("button", { name: "Thêm vai trò" }));
  expect(within(form).getByRole("button", { name: "Thêm" })).toBeDisabled();
  await userEvent.selectOptions(within(form).getByLabelText("Vai trò"), "r_sale");
  await userEvent.selectOptions(within(form).getByLabelText("Đơn vị"), "ou_kd");
  await userEvent.click(within(form).getByRole("button", { name: "Thêm" }));
  expect(await screen.findByLabelText("Đường dẫn đặt mật khẩu")).toHaveValue(`${window.location.origin}/#/dat-mat-khau/tok`);
  expect(calls.find((c) => c.method === "POST")!.body).toEqual({ email: "nam@example.vn", name: "Nam", trial: true, is_admin: false, roles: [{ role_id: "r_sale", org_unit_id: "ou_kd" }] });
});

test("quản trị sửa mã nhân viên và khóa người", async () => {
  window.location.hash = "#/nguoi-dung";
  const locked = PEOPLE.people.map((p) => (p.id === "u2" ? { ...p, active: false } : p));
  const { calls } = mockFetch(signedIn([{ path: "/api/people", body: PEOPLE }, { method: "PUT", path: "/api/people/u2/sources", body: PEOPLE.people },
    { method: "PATCH", path: "/api/people/u2", body: locked }], BOSS));
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Sửa Lan" }));
  await userEvent.clear(screen.getByLabelText("Odoo"));
  await userEvent.type(screen.getByLabelText("Odoo"), "18");
  await userEvent.click(screen.getByRole("button", { name: "Lưu mã" }));
  await userEvent.click(screen.getByRole("button", { name: "Khóa tài khoản" }));
  await userEvent.click(screen.getByRole("button", { name: "Khóa" }));
  expect(await screen.findByText("Đã khóa")).toBeInTheDocument();
  expect(calls.filter((c) => c.method !== "GET").map((c) => c.body)).toEqual([{ sources: { sys_3: "18" } }, { active: false }]);
});
