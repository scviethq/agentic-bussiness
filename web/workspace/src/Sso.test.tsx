import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";
import { App } from "./App";
import type { SsoSetup } from "./api";
import { BOSS, LAN, MENU, PEOPLE, mockFetch, type Route } from "./testing";

beforeEach(() => { window.location.hash = ""; sessionStorage.clear(); });

const OUT: Route = { path: "/api/me", status: 401, body: { detail: "Hãy đăng nhập" } };
const offer = (over = {}): Route => ({ path: "/api/sso", body: { on: true, kind: "google", required: false, ...over } });
const SETUP: SsoSetup = { kind: null, place: "", client_id: "", set_at: null, secret_lost: false, required: false, linked: 0, back: "https://viec.example.vn/api/sso/callback", moved: false, problem: null, problem_at: null };
const DONE: SsoSetup = { ...SETUP, kind: "google", place: "example.vn", client_id: "ung-dung", set_at: "2027-01-02T03:00:00Z" };

test("trang đăng nhập có nút của công ty, và nhớ trang đang mở", async () => {
  window.location.hash = "#/ho-so/abc-1";
  mockFetch([OUT, offer()]);
  render(<App />);
  const link = await screen.findByRole("link", { name: "Đăng nhập bằng Google" });
  expect(link).toHaveAttribute("href", "/api/sso/start");
  expect(screen.getByLabelText("Mật khẩu")).toBeInTheDocument();
  link.addEventListener("click", (e) => e.preventDefault());
  await userEvent.click(link);
  expect(sessionStorage.getItem("ve-lai")).toBe("#/ho-so/abc-1");
});

test("vào xong thì về đúng trang cũ, và địa chỉ không còn mã", async () => {
  sessionStorage.setItem("ve-lai", "#/v/view_stock");
  window.location.hash = "#/dang-nhap/xong";
  mockFetch([{ path: "/api/me", body: LAN }, { path: "/api/me/menu", body: MENU }]);
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Tra tồn kho" })).toBeInTheDocument();
  expect(window.location.hash).toBe("#/v/view_stock");
  expect(sessionStorage.getItem("ve-lai")).toBeNull();
});

test("hỏng thì nói rõ phải hỏi ai, lần sau được chọn tài khoản khác", async () => {
  window.location.hash = "#/dang-nhap/chua-them";
  mockFetch([OUT, offer()]);
  render(<App />);
  expect(await screen.findByRole("alert")).toHaveTextContent("chưa được thêm vào đây");
  expect(screen.getByRole("link", { name: "Đăng nhập bằng Google" })).toHaveAttribute("href", "/api/sso/start?choose=true");
  expect(window.location.hash).toBe("#/");
});

test("mã lạ trên địa chỉ không hiện thành chữ", async () => {
  window.location.hash = "#/dang-nhap/goi-so-0900";
  mockFetch([OUT, offer()]);
  render(<App />);
  await screen.findByRole("link", { name: "Đăng nhập bằng Google" });
  expect(screen.queryByRole("alert")).toBeNull();
  expect(document.body.textContent).not.toContain("0900");
});

test("bắt buộc thì ô mật khẩu chỉ còn cho quản trị; không khai thì trang như cũ", async () => {
  mockFetch([OUT, offer({ kind: "microsoft", required: true })]);
  const { unmount } = render(<App />);
  expect(await screen.findByRole("link", { name: "Đăng nhập bằng Microsoft" })).toBeInTheDocument();
  expect(screen.getByText("Quản trị hoặc tài khoản thử").closest("details")).not.toHaveAttribute("open");
  unmount();
  mockFetch([OUT, { path: "/api/sso", body: { on: false, kind: null, required: false } }]);
  render(<App />);
  expect(await screen.findByLabelText("Email")).toHaveFocus();
  expect(screen.queryByText("hoặc")).toBeNull();
});

test("quản trị khai Google rồi bắt buộc", async () => {
  window.location.hash = "#/dang-nhap-cong-ty";
  const { calls } = mockFetch([{ path: "/api/me", body: BOSS }, { path: "/api/me/menu", body: MENU }, { path: "/api/sso/setup", body: SETUP },
    { method: "PUT", path: "/api/sso/setup", body: { ...DONE, linked: 2 } }, { method: "POST", path: "/api/sso/required", body: { ...DONE, linked: 2, required: true } }]);
  render(<App />);
  await userEvent.click(await screen.findByLabelText("Google Workspace"));
  expect(screen.getByText(SETUP.back)).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Tên miền công ty"), "example.vn");
  await userEvent.type(screen.getByLabelText("Client ID"), "ung-dung");
  await userEvent.type(screen.getByLabelText("Client secret"), "khoa");
  await userEvent.click(screen.getByRole("button", { name: "Lưu" }));
  expect(await screen.findByText("2 người")).toBeInTheDocument();
  expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ kind: "google", place: "example.vn", client_id: "ung-dung", secret: "khoa" });
  await userEvent.click(screen.getByRole("button", { name: "Bắt buộc mọi người" }));
  await userEvent.click(screen.getByRole("button", { name: "Bắt buộc" }));
  expect(await screen.findByText("Đang bắt buộc.")).toBeInTheDocument();
});

test("chưa ai vào được thì chưa bắt buộc được; sửa mà giữ nguyên thì không phải nhập lại khóa", async () => {
  window.location.hash = "#/dang-nhap-cong-ty";
  const { calls } = mockFetch([{ path: "/api/me", body: BOSS }, { path: "/api/me/menu", body: MENU }, { path: "/api/sso/setup", body: { ...DONE, problem: "Mã ứng dụng hoặc khóa ứng dụng không đúng", problem_at: "2027-01-02T03:00:00Z" } }, { method: "PUT", path: "/api/sso/setup", body: DONE }]);
  render(<App />);
  expect(await screen.findByText(/Mã ứng dụng hoặc khóa ứng dụng không đúng/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Bắt buộc mọi người" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Sửa" }));
  await userEvent.click(screen.getByRole("button", { name: "Lưu" }));
  await waitFor(() => expect(calls.find((c) => c.method === "PUT")?.body).toMatchObject({ secret: null }));
});

test("bỏ nối, và thêm người khi đang bắt buộc", async () => {
  window.location.hash = "#/nguoi-dung";
  const people = { ...PEOPLE, people: [PEOPLE.people[0], { ...PEOPLE.people[1], sso: true }] };
  const { calls } = mockFetch([{ path: "/api/me", body: BOSS }, { path: "/api/me/menu", body: MENU }, { path: "/api/people", body: people },
    { method: "POST", path: "/api/people", status: 201, body: { token: null } }, { method: "DELETE", path: "/api/people/u2/sso", body: PEOPLE.people }]);
  render(<App />);
  expect(await screen.findByText("Tài khoản công ty")).toBeInTheDocument();
  expect(screen.queryByText("Chưa đặt mật khẩu")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Sửa Lan" }));
  await userEvent.click(screen.getByRole("button", { name: "Bỏ nối tài khoản công ty" }));
  await waitFor(() => expect(screen.queryByText("Tài khoản công ty")).toBeNull());
  await userEvent.click(screen.getByRole("button", { name: "Thêm người" }));
  await userEvent.type(screen.getByLabelText("Tên"), "Bình");
  await userEvent.type(screen.getByLabelText("Email"), "binh@example.vn");
  await userEvent.click(screen.getByRole("button", { name: "Thêm" }));
  expect(await screen.findByRole("status")).toHaveTextContent("đăng nhập bằng tài khoản công ty");
  expect(calls.some((c) => c.method === "DELETE")).toBe(true);
});
