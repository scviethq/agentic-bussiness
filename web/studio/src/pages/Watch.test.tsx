import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import type { WatchOut } from "../api";
import { LAN, business, mockFetch } from "../testing";
import { SecretKey } from "./SecretKey";
import { Watch } from "./Watch";

const row = (over: Partial<WatchOut> = {}): WatchOut => ({
  slug: "duc-anh", name: "Công ty Đức Anh", status: "running", operation: null, bundle_version: "0.20.0", asked_at: "2027-01-02T03:00:00Z", partial: false, late: false, problems: [], ...over,
});
const STUCK = { code: "runs_stuck", text: "3 hồ sơ đang kẹt vì lỗi, chờ người xử lý.", todo: "Chủ doanh nghiệp mở hồ sơ đó.", since: "2027-01-02T01:30:00Z" };

test("việc cần xử lý đứng trên, kèm cách làm và từ lúc nào", async () => {
  mockFetch([{ path: "/api/watch", body: [row(), row({ slug: "minh-phat", name: "Minh Phát", problems: [STUCK] })] }]);
  render(<Watch />);
  const box = await screen.findByRole("region", { name: "Minh Phát" });
  expect(within(box).getByText(STUCK.text)).toBeInTheDocument();
  expect(within(box).getByText(STUCK.todo)).toBeInTheDocument();
  expect(within(box).getByText("Từ 08:30 02/01/2027")).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Công ty Đức Anh" })).toBeNull();
  expect(screen.getByRole("row", { name: /Công ty Đức Anh Ổn 0.20.0/ })).toBeInTheDocument();
});

test("mọi thứ ổn thì nói là ổn", async () => {
  mockFetch([{ path: "/api/watch", body: [row()] }]);
  render(<Watch />);
  expect(await screen.findByText("Không có việc nào cần xử lý")).toBeInTheDocument();
});

test("Studio ngừng đi hỏi thì không được nói là ổn", async () => {
  mockFetch([{ path: "/api/watch", body: [row({ late: true })] }]);
  render(<Watch />);
  expect(await screen.findByRole("alert")).toHaveTextContent("ngừng đi hỏi thăm");
  expect(screen.queryByText("Không có việc nào cần xử lý")).toBeNull();
});

test.each([
  [{ partial: true, bundle_version: "0.13.0" }, /Bản 0.13.0 chưa tự xét mình được/],
  [{ asked_at: null }, /Chưa hỏi thăm lần nào/],
  [{ status: "paused", asked_at: null }, /Tạm dừng/],
  [{ operation: "upgrade", status: "upgrading" }, /Đang nâng cấp/],
])("tình trạng %o", async (over, text) => {
  mockFetch([{ path: "/api/watch", body: [row(over)] }]);
  render(<Watch />);
  expect(await screen.findByRole("row", { name: text })).toBeInTheDocument();
});

test("thanh bên đếm số việc và mở trang", async () => {
  window.history.replaceState(null, "", "/#/van-hanh");
  mockFetch([{ path: "/api/me", body: { ...LAN, next: null } }, { path: "/api/watch", body: [row({ problems: [STUCK, { ...STUCK, code: "ai_budget" }] })] }]);
  render(<App />);
  const link = await screen.findByRole("link", { name: /Vận hành/ });
  await waitFor(() => expect(link).toHaveTextContent("2"));
  expect(link).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("heading", { level: 1, name: "Vận hành" })).toBeInTheDocument();
});

test("đổi khóa phải xác nhận, và nói đã làm gì", async () => {
  const user = userEvent.setup();
  const { calls } = mockFetch([{ method: "POST", path: "/api/businesses/duc-anh/key", body: { resealed: 12 } }]);
  render(<SecretKey business={business({ status: "running" })} />);
  await user.click(screen.getByRole("button", { name: "Đổi khóa" }));
  expect(calls).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "Đổi khóa ngay" }));
  expect(await screen.findByRole("status")).toHaveTextContent("12 mục");
});

test("không đổi được thì nói lý do", async () => {
  const user = userEvent.setup();
  mockFetch([{ method: "POST", path: "/api/businesses/duc-anh/key", status: 409, body: { detail: "Hãy bấm Nâng cấp trước" } }]);
  render(<SecretKey business={business({ status: "running" })} />);
  await user.click(screen.getByRole("button", { name: "Đổi khóa" }));
  await user.click(screen.getByRole("button", { name: "Đổi khóa ngay" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Nâng cấp");
});
