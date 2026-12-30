import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";
import { App } from "./App";
import type { AiSetup, AiTurn } from "./api";
import { BOSS, LAN, MENU, mockFetch, type Route } from "./testing";

const TURN: AiTurn = {
  id: "t1", question: "nợ của Đại lý Hai", answer: "Đại lý Hai nợ **5.000.000 đ**\n- xem [ở đây](http://xau.example)", status: "done", error: null, fake: false, at: "2026-12-30T03:00:00Z",
  steps: [{ label: "Công nợ của từng khách", asked: [{ label: "Kỳ", value: ["2026-12-01", "2026-12-31"] }], at: "2026-12-30T03:00:00Z", sources: ["Odoo"], as_of: "2026-12-30T03:00:00Z", rows: 3, notes: [] }], cards: [],
};
const CARD = { id: "c1", title: "Lên đơn nhanh", org_unit: "Phòng Kinh doanh", input: [{ label: "Đại lý", type: "string", value: "Đại lý Hai" }], status: "open" as const, run_id: null };
const base = (me = LAN): Route[] => [{ path: "/api/me", body: me }, { path: "/api/me/menu", body: MENU }, { path: "/api/work/counts", body: { tasks: 0, approvals: 0, notices: 0 } },
  { path: "/api/ai", body: { off: null, conversations: [{ id: "v0", at: "2026-12-29T03:00:00Z", title: "tồn kho" }] } },
  { path: /\/api\/pick\/customer_id/, body: [{ id: "KH-2", name: "Đại lý Hai", hint: "KH-2" }] }];
const talk = (turns: AiTurn[]) => ({ path: /conversations\/v1/, body: { version: "1", running: false, turns } });

beforeEach(() => { window.location.hash = "#/ai"; });

test("chọn khách bằng @, hỏi, rồi xem câu trả lời kèm nhật ký", async () => {
  const user = userEvent.setup();
  const { calls } = mockFetch([...base(), { method: "POST", path: "/api/ai/ask", body: { conversation_id: "v1", turn_id: "t1" } }, talk([TURN])]);
  render(<App />);
  await user.type(await screen.findByLabelText("Câu hỏi"), "nợ của @hai");
  await user.click(await screen.findByRole("option", { name: /Đại lý Hai/ }));
  await user.type(screen.getByLabelText("Câu hỏi"), "thế nào{Enter}");
  expect(await screen.findByText("5.000.000 đ")).toBeInTheDocument();
  expect(calls.find((c) => c.path === "/api/ai/ask")!.body).toEqual({ conversation_id: null, text: "nợ của @Đại lý Hai thế nào", mentions: [{ text: "@Đại lý Hai", key: "customer_id", id: "KH-2" }], picked: {} });
  expect(screen.queryByRole("link", { name: /ở đây/ })).toBeNull(); // đường dẫn AI viết ra không bấm được
  await user.click(screen.getByText("AI đã làm 1 bước"));
  expect(screen.getByText("Kỳ: 01/12/2026 đến 31/12/2026")).toBeInTheDocument();
  expect(screen.getByText(/3 dòng từ Odoo, số liệu lúc 10:00/)).toBeInTheDocument();
});

test("tên khớp nhiều người thì hỏi lại ngay trên màn hình", async () => {
  const user = userEvent.setup();
  const { calls } = mockFetch([...base(), { method: "POST", path: "/api/ai/ask", body: { unsure: [{ text: "Đại lý Hai", choices: [{ code: "cus_a", hint: "mã KH-2" }, { code: "cus_b", hint: "mã KH-9" }] }] } }]);
  render(<App />);
  await user.type(await screen.findByLabelText("Câu hỏi"), "nợ của Đại lý Hai{Enter}");
  const ask = await screen.findByRole("group", { name: "“Đại lý Hai” là ai?" });
  expect(screen.getByRole("button", { name: "Hỏi tiếp" })).toBeDisabled();
  await user.click(within(ask).getByLabelText(/KH-9/));
  await user.click(screen.getByRole("button", { name: "Hỏi tiếp" }));
  await waitFor(() => expect(calls.filter((c) => c.path === "/api/ai/ask")[1].body).toMatchObject({ picked: { "Đại lý Hai": "cus_b" } }));
});

test("thẻ chỉ gửi khi bấm xác nhận, hỏng thì nói lý do và còn bấm lại được", async () => {
  const user = userEvent.setup();
  window.location.hash = "#/ai/v1";
  const { calls } = mockFetch([...base(), talk([{ ...TURN, cards: [CARD] }]), { method: "POST", path: "/api/ai/cards/c1", status: 409, body: { detail: "Chưa có kết nối" } }]);
  render(<App />);
  const card = await screen.findByRole("group", { name: "Lên đơn nhanh" });
  expect(calls.some((c) => c.method === "POST")).toBe(false);
  await user.click(within(card).getByRole("button", { name: "Xác nhận gửi" }));
  expect(await within(card).findByRole("alert")).toHaveTextContent("Chưa có kết nối");
  expect(within(card).getByRole("button", { name: "Xác nhận gửi" })).toBeEnabled();
});

test("AI chưa bật thì không có ô hỏi", async () => {
  mockFetch([{ path: "/api/ai", body: { off: "AI chưa được bật", conversations: [] } }, ...base()]);
  render(<App />);
  expect(await screen.findByText("AI chưa được bật.")).toBeInTheDocument();
  expect(screen.queryByLabelText("Câu hỏi")).toBeNull();
});

test("quản trị nhập khóa rồi mới bật được cho số liệu thật", async () => {
  const user = userEvent.setup();
  window.location.hash = "#/quan-tri-ai";
  const none: AiSetup = { key: false, models: {}, down: null, real_on_at: null, spent: 2_500_000, calls: 12, suspect: 1, budget: 3_000_000, stops: true, near: true };
  const some = { ...none, key: true, models: { fast: "claude-opus-5-6" } };
  const { calls } = mockFetch([...base(BOSS), { path: "/api/ai/settings", body: none }, { method: "PUT", path: "/api/ai/key", body: some }, { method: "POST", path: "/api/ai/real", body: { ...some, real_on_at: "2026-12-30T03:00:00Z" } }]);
  render(<App />);
  expect(await screen.findByRole("button", { name: "Bật cho số liệu thật" })).toBeDisabled();
  expect(screen.getByText("Đã dùng quá 80% ngân sách.")).toBeInTheDocument();
  await user.type(screen.getByLabelText("Khóa API của Anthropic"), "sk-1");
  await user.click(screen.getByRole("button", { name: "Lưu khóa" }));
  await user.click(await screen.findByRole("button", { name: "Bật cho số liệu thật" }));
  expect(calls.some((c) => c.path === "/api/ai/real")).toBe(false);
  await user.click(screen.getByRole("button", { name: "Bật AI" }));
  expect(await screen.findByText("Đang bật")).toBeInTheDocument();
});
