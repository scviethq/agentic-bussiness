import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "./App";
import { ADMIN, LAN, business, mockFetch, type Route } from "./testing";

const OUT = { path: "/api/me", status: 401, body: { detail: "Hãy đăng nhập" } };
const LOGIN = { method: "POST", path: "/api/login" };

function open(hash: string, routes: Route[]) {
  window.history.replaceState(null, "", `/${hash}`);
  const mock = mockFetch(routes);
  render(<App />);
  return { ...mock, routes, user: userEvent.setup() };
}

async function login(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText("Email"), "lan@example.vn");
  await user.type(screen.getByLabelText("Mật khẩu"), "một câu dài dễ nhớ");
  await user.click(screen.getByRole("button", { name: "Đăng nhập" }));
}

test("đăng nhập đúng thì vào danh sách, và thấy tên mình", async () => {
  const { calls, user } = open("", [OUT, { ...LOGIN, body: LAN }, { path: "/api/businesses", body: [] }]);
  await login(user);
  expect(await screen.findByText("Chưa có doanh nghiệp nào")).toBeInTheDocument();
  expect(screen.getByText("Lan")).toBeInTheDocument();
  expect(calls.find((c) => c.path === "/api/login")?.body).toEqual({ email: "lan@example.vn", password: "một câu dài dễ nhớ" });
  expect(sessionStorage.length + localStorage.length).toBe(0);
});

test.each([[401, "Email hoặc mật khẩu không đúng"], [429, "Thử sai quá nhiều lần, hãy đợi 15 phút rồi thử lại"]])(
  "đăng nhập bị từ chối %i thì nói lý do và giữ email", async (status, detail) => {
    const { user } = open("", [OUT, { ...LOGIN, status, body: { detail } }]);
    await login(user);
    expect(await screen.findByRole("alert")).toHaveTextContent(detail);
    expect(screen.getByLabelText("Email")).toHaveValue("lan@example.vn");
    expect(screen.queryByText(/Phiên đã hết/)).toBeNull();
  });

test("ô đăng nhập để trình duyệt nhớ giúp được", async () => {
  open("", [OUT]);
  expect(await screen.findByLabelText("Email")).toHaveAttribute("autocomplete", "username");
  expect(screen.getByLabelText("Mật khẩu")).toHaveAttribute("autocomplete", "current-password");
  expect(screen.queryByText(/Phiên đã hết/)).toBeNull(); // mở lần đầu thì chưa có phiên nào để hết
});

test("hết phiên giữa chừng: đăng nhập lại rồi về đúng trang đang xem", async () => {
  const { user, routes } = open("#/b/duc-anh", [
    { path: "/api/me", body: LAN }, { ...LOGIN, body: LAN },
    { path: "/api/businesses/duc-anh", status: 401, body: { detail: "Hãy đăng nhập" } },
    { path: "/api/businesses/duc-anh/members", body: [] }]);
  expect(await screen.findByText("Phiên đã hết, hãy đăng nhập lại.")).toBeInTheDocument();
  routes[2] = { path: "/api/businesses/duc-anh", body: business({ status: "draft" }) };
  await login(user);
  expect(await screen.findByRole("heading", { name: "Công ty Đức Anh" })).toBeInTheDocument();
  expect(window.location.hash).toBe("#/b/duc-anh");
});

test("máy chủ không trả lời thì không đẩy về trang đăng nhập", async () => {
  const { routes, user } = open("", [{ path: "/api/me", status: 502, body: {} }, { path: "/api/businesses", body: [] }]);
  expect(await screen.findByRole("alert")).toHaveTextContent("Lỗi 502");
  expect(screen.queryByLabelText("Mật khẩu")).toBeNull();
  routes[0] = { path: "/api/me", body: LAN };
  await user.click(screen.getByRole("button", { name: "Thử lại" }));
  expect(await screen.findByText("Chưa có doanh nghiệp nào")).toBeInTheDocument();
});

test("đăng xuất", async () => {
  const { calls, user } = open("", [{ path: "/api/me", body: LAN }, { path: "/api/businesses", body: [] },
    { method: "POST", path: "/api/logout", status: 204 }]);
  await user.click(await screen.findByRole("button", { name: "Đăng xuất" }));
  expect(await screen.findByLabelText("Mật khẩu")).toBeInTheDocument();
  expect(screen.queryByText(/Phiên đã hết/)).toBeNull();
  expect(calls.some((c) => c.path === "/api/logout")).toBe(true);
});

test("chỉ quản trị thấy Tài khoản; BA gõ thẳng địa chỉ cũng không vào", async () => {
  const { calls } = open("#/tai-khoan", [{ path: "/api/me", body: LAN }, { path: "/api/businesses", body: [] }]);
  expect(await screen.findByText("Chưa có doanh nghiệp nào")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Tài khoản" })).toBeNull();
  expect(calls.some((c) => c.path === "/api/users")).toBe(false);
});

test("quản trị mở trang Tài khoản; chưa có tên thì hiện email", async () => {
  const { user } = open("", [{ path: "/api/me", body: ADMIN }, { path: "/api/businesses", body: [] }, { path: "/api/users", body: [] }]);
  await user.click(await screen.findByRole("link", { name: "Tài khoản" }));
  expect(await screen.findByRole("heading", { name: "Tài khoản" })).toBeInTheDocument();
  expect(screen.getByText("admin@example.vn")).toBeInTheDocument();
});

test("mở đường dẫn đặt mật khẩu không gọi máy chủ cho tới khi bấm nút", async () => {
  const { calls, user } = open("#/dat-mat-khau/bi-mat_1", [
    { method: "POST", path: "/api/password", body: LAN }, { path: "/api/businesses", body: [] }]);
  expect(screen.getByRole("heading", { name: "Đặt mật khẩu" })).toBeInTheDocument();
  await act(() => new Promise((r) => setTimeout(r, 20)));
  expect(calls).toEqual([]);
  const first = screen.getByLabelText("Mật khẩu mới");
  expect(first).toHaveAttribute("autocomplete", "new-password");
  await user.type(first, "một câu dài dễ nhớ");
  await user.type(screen.getByLabelText("Gõ lại mật khẩu"), "một câu dài dễ nhơ");
  await user.click(screen.getByRole("button", { name: "Lưu và vào Studio" }));
  expect(screen.getByRole("alert")).toHaveTextContent("Hai lần gõ không khớp");
  expect(calls).toEqual([]);
  await user.type(screen.getByLabelText("Gõ lại mật khẩu"), "{Backspace}ớ");
  await user.click(screen.getByRole("button", { name: "Lưu và vào Studio" }));
  expect(await screen.findByText("Chưa có doanh nghiệp nào")).toBeInTheDocument();
  expect(calls[0].body).toEqual({ token: "bi-mat_1", password: "một câu dài dễ nhớ" });
  expect(window.location.href).not.toContain("bi-mat");
});

test("đường dẫn hỏng thì nói phải làm gì", async () => {
  const detail = "Đường dẫn đã dùng hoặc hết hạn, hãy xin quản trị đường dẫn mới";
  const { user } = open("#/dat-mat-khau/x", [{ method: "POST", path: "/api/password", status: 410, body: { detail } }]);
  await user.type(screen.getByLabelText("Mật khẩu mới"), "một câu dài dễ nhớ");
  await user.type(screen.getByLabelText("Gõ lại mật khẩu"), "một câu dài dễ nhớ");
  await user.click(screen.getByRole("button", { name: "Lưu và vào Studio" }));
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(detail));
});

test("Studio bật bước hai: quét mã, gõ sai rồi đúng thì vào", async () => {
  const user = userEvent.setup();
  const step = { method: "POST", path: "/api/second-step", status: 422, body: { detail: "Mã không đúng" } as unknown };
  const { calls } = mockFetch([{ path: "/api/me", status: 401 }, { ...LOGIN, body: { ...LAN, next: "setup" } },
    { method: "POST", path: "/api/second-step/setup", body: { secret: "ABCDEFGH", held: "giu-ho", qr: ["10", "01"] } }, step, { path: "/api/businesses", body: [] }]);
  render(<App />);
  await login(user);
  expect(await screen.findByRole("img", { name: /Mã QR/ })).toBeInTheDocument();
  expect(calls.some((c) => c.path === "/api/businesses")).toBe(false);
  await user.type(screen.getByLabelText("Mã 6 số"), "123 456");
  await user.click(screen.getByRole("button", { name: "Tiếp tục" }));
  expect(await screen.findByText("Mã không đúng")).toBeInTheDocument();
  Object.assign(step, { status: 200, body: { ...LAN, next: null } });
  await user.click(screen.getByRole("button", { name: "Tiếp tục" }));
  expect(await screen.findByRole("button", { name: "Đăng xuất" })).toBeInTheDocument();
  expect(calls.filter((c) => c.path === "/api/second-step").at(-1)!.body).toEqual({ code: "123456", held: "giu-ho" });
});
