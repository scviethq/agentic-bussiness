import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import type { Method, Run } from "./api";
import { App } from "./App";
import { finish, readNumber, type Typed } from "./forms/Fields";
import { sheet } from "./sheet";
import { LAN, MENU, data, mockFetch, type Route } from "./testing";

const SEND: Method = {
  key: "create", label: "Gửi đơn", kind: "start", block: "form", event: "submit", confirm: null, with: {}, target: null, cannot: null, units: [{ id: "ou_kd", name: "Phòng Kinh doanh" }],
  fields: [{ key: "customer_id", label: "Đại lý", type: "string", required: true, default: null, pick: "customer_id" }, { key: "items", label: "Mặt hàng", type: "list", required: true, default: null, pick: "product_id" },
    { key: "discount", label: "Chiết khấu", type: "percent", required: true, default: 0, pick: null }],
};
const OPEN: Method = { key: "order", label: "Lên đơn", kind: "open", block: "calendar", event: "row", confirm: null, with: { customer_id: "$row.customer_id" }, target: "view_order", units: [], cannot: null, fields: [] };
const menu = (send = SEND) => ({
  ...MENU, views: {
    ...MENU.views, view_visits: { ...MENU.views.view_visits, methods: [OPEN] },
    view_order: { label: "Lên đơn nhanh", filters: [], methods: [send], blocks: [{ key: "form", kind: "form", title: null, size: "full", ready: true, show: { submit: "create" } }] },
  },
});
const RUN: Run = {
  id: "h1", title: "Đơn nhân viên nhập tay", status: "running", reason: null, requester: "Lan", org_unit: "Phòng Kinh doanh", started_at: "2026-12-30T03:00:00Z", ended_at: null, waiting: "Chờ Trưởng phòng duyệt",
  input: [{ label: "Mặt hàng", type: "list", value: [{ name: "Hàng mẫu C", quantity: 2 }] }], lines: [{ at: "2026-12-30T03:00:00Z", step: null, text: "Lan gửi đơn" }],
  approvals: [], tasks: [], can_cancel: false, cancelling: false, can_pretend: false, sample: true,
};
const ASK = { id: "d1", due_at: null, can_return: true, must_say_why: false, why: "Chiết khấu trên 5%", source: "Chính sách bán hàng, mục 3", level: 1, levels: 1, facts: [{ label: "Chiết khấu", type: "percent", value: 8 }], decided: [] };
const signedIn = (more: Route[], shown: unknown = menu()): Route[] => [...more, { path: "/api/me", body: LAN }, { path: "/api/me/menu", body: shown }, { path: "/api/work/counts", body: { tasks: 1, approvals: 2, notices: 0 } },
  { path: /\/api\/pick\/customer_id/, body: [{ id: "KH-7", name: "Đại lý Bảy", hint: "KH-7" }, { id: "KH-8", name: "Đại lý Tám", hint: "KH-8" }] },
  { path: /\/api\/pick\/product_id/, body: [{ id: "p3", name: "Hàng mẫu C", hint: "C-03" }] },
  { method: "POST", path: /\/preview$/, body: { figures: [{ label: "Giá trị đơn", type: "money", value: 5_600_000 }], approval: "Trưởng phòng", problem: null } }, { path: "/api/runs/h1", body: RUN }];

beforeEach(() => { window.location.hash = ""; });

test("từ lịch thăm bấm Lên đơn, đại lý điền sẵn, gửi thành hồ sơ", async () => {
  const user = userEvent.setup();
  window.location.hash = "#/v/view_visits";
  const { calls } = mockFetch(signedIn([{ path: /view_visits\/blocks/, body: data([{ customer_id: "KH-7", customer_name: "Đại lý Bảy", start_at: "2026-12-30T02:00:00Z" }]) },
    { method: "POST", path: "/api/views/view_order/methods/create", body: { run_id: "h1" } }]));
  render(<App />);
  await user.click(await screen.findByRole("button", { name: "Lên đơn" }));
  await waitFor(() => expect(screen.getByRole("combobox", { name: "Đại lý" })).toHaveValue("Đại lý Bảy"));
  await user.click(screen.getByRole("combobox", { name: "Hàng, dòng 1" }));
  await user.click(await screen.findByRole("option", { name: /Hàng mẫu C/ }));
  await user.type(screen.getByLabelText("Số lượng, dòng 1"), "1.200");
  await user.clear(screen.getByLabelText(/Chiết khấu/));
  await user.type(screen.getByLabelText(/Chiết khấu/), "7,5");
  expect(await screen.findByText("Đơn này sẽ chờ Trưởng phòng duyệt.")).toBeInTheDocument();
  expect(screen.getByText("5.600.000 ₫")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Gửi đơn" }));
  expect(await screen.findByRole("heading", { name: "Đơn nhân viên nhập tay" })).toBeInTheDocument();
  expect(screen.getByText("Hàng mẫu C × 2")).toBeInTheDocument();
  const sent = calls.find((c) => c.path.endsWith("/create"))!.body as { data: unknown; org_unit_id: string };
  expect(sent).toMatchObject({ org_unit_id: "ou_kd", data: { customer_id: "KH-7", items: [{ product_id: "p3", quantity: 1200 }], discount: 7.5 } });
});

test("mất mạng rồi gửi lại thì vẫn cùng một mã gửi, sửa nội dung thì mã khác", async () => {
  const user = userEvent.setup();
  window.location.hash = "#/v/view_order?customer_id=KH-7";
  const { calls } = mockFetch(signedIn([{ method: "POST", path: /\/create$/, status: 503, body: { detail: "Bận" } }]));
  render(<App />);
  await user.click(await screen.findByRole("combobox", { name: "Hàng, dòng 1" }));
  await user.click(await screen.findByRole("option", { name: /Hàng mẫu C/ }));
  const quantity = screen.getByLabelText("Số lượng, dòng 1");
  await user.type(quantity, "2");
  const send = async () => { await user.click(screen.getByRole("button", { name: "Gửi đơn" })); await screen.findByText("Bận"); };
  await send(); await send();
  await user.type(quantity, "0");
  await send();
  const ids = calls.filter((c) => c.path.endsWith("/create")).map((c) => (c.body as { request_id: string }).request_id);
  expect(ids).toHaveLength(3);
  expect(ids[0]).toBe(ids[1]);
  expect(ids[2]).not.toBe(ids[0]);
});

test("mã khách lạ trên đường dẫn thì bỏ chọn; chưa ghi được thì nói ngay", async () => {
  window.location.hash = "#/v/view_order?customer_id=LA";
  mockFetch(signedIn([]));
  const { unmount } = render(<App />);
  await waitFor(() => expect(screen.getByRole("combobox", { name: "Đại lý" })).toHaveValue(""));
  unmount();
  mockFetch(signedIn([], menu({ ...SEND, cannot: "Chưa ghi được vào “Odoo”" })));
  render(<App />);
  expect(await screen.findByText(/Chưa ghi được vào/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Gửi đơn" })).toBeNull();
});

test("duyệt: từ chối phải có lý do, người khác đã duyệt thì nói rõ rồi hiện tình trạng mới", async () => {
  const user = userEvent.setup();
  window.location.hash = "#/ho-so/h1";
  let done = false;
  const { calls } = mockFetch(signedIn([{ method: "POST", path: "/api/approvals/d1", status: 409, body: { detail: "Đã có người xử lý" } },
    { path: "/api/runs/h1", get body() { return done ? RUN : { ...RUN, approvals: [ASK] }; } }]));
  render(<App />);
  const box = await screen.findByRole("region", { name: "Chờ bạn duyệt" });
  expect(box).toHaveTextContent("Chính sách bán hàng, mục 3");
  await user.click(within(box).getByRole("button", { name: "Từ chối" }));
  expect(within(box).getByRole("alert")).toHaveTextContent("ghi lý do");
  expect(calls.some((c) => c.method === "POST")).toBe(false);
  done = true;
  await user.click(within(box).getByRole("button", { name: "Duyệt" }));
  expect(await screen.findByText("Đã có người xử lý")).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Chờ bạn duyệt" })).toBeNull();
  expect(calls.find((c) => c.method === "POST")!.body).toEqual({ decision: "approved", reason: null });
});

test("trang tự cập nhật mà không mất những gì đang gõ", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    window.location.hash = "#/ho-so/h1";
    const { calls } = mockFetch(signedIn([{ path: "/api/runs/h1", body: { ...RUN, approvals: [ASK] } }]));
    render(<App />);
    const reason = await screen.findByRole("textbox");
    fireEvent.change(reason, { target: { value: "đang gõ dở" } });
    const before = calls.filter((c) => c.path === "/api/runs/h1").length;
    await act(() => vi.advanceTimersByTimeAsync(4100));
    expect(calls.filter((c) => c.path === "/api/runs/h1").length).toBeGreaterThan(before);
    expect(screen.getByRole("textbox")).toHaveValue("đang gõ dở");
  } finally { vi.useRealTimers(); }
});

test("hồ sơ kẹt: bỏ qua thì phải nhập số bước sau cần và xác nhận đã xem ở nguồn", async () => {
  const user = userEvent.setup();
  window.location.hash = "#/ho-so/h1";
  const task = { id: "v1", kind: "stuck", step: "Ghi đơn", note: "Odoo không trả lời", due_at: null, fields: [], values: {}, can_skip: true, unclear: true,
    needs: [{ key: "order_code", label: "Số đơn", type: "string", required: true, default: null, pick: null }] };
  const { calls } = mockFetch(signedIn([{ method: "POST", path: "/api/runs/h1/resolve", status: 204 }, { path: "/api/runs/h1", body: { ...RUN, status: "exception", tasks: [task] } }]));
  render(<App />);
  await user.click(await screen.findByLabelText(/Bỏ qua bước này/));
  await user.type(screen.getByLabelText("Số đơn"), "S0042");
  await user.click(screen.getByLabelText("Tôi đã xem ở phần mềm nguồn"));
  await user.type(screen.getByLabelText("Lý do"), "Đã ghi tay");
  await user.click(screen.getByRole("button", { name: "Xác nhận" }));
  await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ action: "skip", reason: "Đã ghi tay", data: { order_code: "S0042" }, source_checked: true }));
});

test("việc của tôi và hộp duyệt, có số đang chờ ở menu, nhờ người duyệt thay", async () => {
  const user = userEvent.setup();
  window.location.hash = "#/viec-cua-toi";
  const item = { title: "Đơn hàng", requester: "Lan", input: RUN.input, created_at: "2026-12-30T03:00:00Z", due_at: "2020-01-01T00:00:00Z", run_id: "h1" };
  const { calls } = mockFetch(signedIn([
    { path: "/api/work", body: { tasks: [{ ...item, id: "v1", kind: "form", step: "Kiểm lại đơn", note: null }], approvals: [{ ...item, id: "d1" }], mine: [], notices: [{ id: "1", run_id: "h1", text: "Đơn đã xong", created_at: item.created_at, read_at: null }] } },
    { path: "/api/delegations", body: { roles: [{ role_id: "r_head", org_unit_id: "ou_kd", name: "Trưởng phòng" }], people: [{ id: "u3", name: "Nam" }], current: [] } },
    { method: "POST", path: "/api/delegations", status: 204 }]));
  render(<App />);
  expect(await screen.findByText("Kiểm lại đơn")).toBeInTheDocument();
  expect(screen.getByText(/Đã quá hạn/)).toBeInTheDocument();
  expect(await screen.findByRole("link", { name: /Hộp duyệt.*2 đang chờ/ })).toBeInTheDocument();
  await user.click(screen.getByRole("link", { name: /Hộp duyệt/ }));
  act(() => { window.dispatchEvent(new HashChangeEvent("hashchange")); });
  expect(await screen.findByRole("link", { name: "Xem và duyệt" })).toHaveAttribute("href", "#/ho-so/h1");
  await user.click(await screen.findByRole("button", { name: "Nhờ người duyệt thay" }));
  await user.selectOptions(screen.getByLabelText("Người duyệt thay"), "Nam");
  await user.click(screen.getByRole("button", { name: "Nhờ duyệt thay" }));
  await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({ to_user: "u3", role_id: "r_head", org_unit_id: "ou_kd" }));
});

test("đọc số kiểu Việt Nam, không đoán khi mập mờ", () => {
  expect(["1200", "1.200", "2,5", "1.200.000,5"].map(readNumber)).toEqual([1200, 1200, 2.5, 1200000.5]);
  expect(["2.5", "1,2,3", "abc", "", "12.00"].map(readNumber)).toEqual([null, null, null, null, null]);
  const typed = (lines: [string, string][]): Typed => ({ customer_id: "k", discount: "0", items: lines.map(([product_id, quantity]) => ({ product_id, quantity })) });
  const say = (l: [string, string][]) => (finish(SEND.fields, typed(l)) as { problem?: string }).problem;
  expect(say([["", ""]])).toBe("Chưa nhập Mặt hàng");
  expect(say([["a", "0"]])).toMatch(/lớn hơn 0/);
  expect(say([["", "2"]])).toMatch(/chưa chọn hàng/);
  expect(say([["a", "1"], ["a", "2"]])).toMatch(/hai dòng/);
  expect(say([["a", "1"], ["", ""]])).toBeUndefined();
});

test("bảng tải về: số nguyên dạng số, chữ không thành công thức", () => {
  const columns = { b: { label: "Tiền", format: "money" as const, order: 1 }, a: { label: "Tên", order: 0 } };
  expect(sheet(columns, [{ a: "=HYPERLINK(1)", b: -1200.5 }, { a: "Bơm\tA", b: null }])).toBe("Tên\tTiền\r\n'=HYPERLINK(1)\t-1200,5\r\nBơm A\t");
});
