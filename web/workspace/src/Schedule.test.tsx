import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import type { Method, Run, View } from "./api";
import { App } from "./App";
import { LAN, MENU, data, mockFetch, type Route } from "./testing";

const plain = { confirm: null, with: {}, target: null, units: [], cannot: null, fields: [], block: null, event: "toolbar" };
const MOVE: Method = {
  ...plain, key: "move", label: "Dời lệnh", kind: "write", block: "plan", event: "drag", confirm: "Dời lệnh này sang máy và giờ mới?",
  with: { job_id: "$row.id", machine_id: "$event.row", planned_start: "$event.start", seen_start: "$row.planned_start" },
  fields: [{ key: "machine_id", label: "Máy", type: "string", required: false, default: null, pick: null }, { key: "planned_start", label: "Bắt đầu", type: "datetime", required: true, default: null, pick: null }],
};
const ASK_AI: Method = { ...plain, key: "ask_late", label: "Hỏi AI về lệnh trễ", kind: "ask", target: "Lệnh nào sẽ xong sau hạn?", with: { period: "$filters.week" } };
const PLAN = { row: "machine_name", title: "job_code", start: "planned_start", end: "planned_end", due: "due_date", status: "status" };
const SCREEN: View = {
  label: "Lịch sản xuất", filters: [{ key: "week", label: "Tuần", type: "date_range", options: null, value: ["2026-12-28", "2027-01-03"] }], methods: [MOVE, ASK_AI],
  blocks: [{ key: "plan", kind: "gantt", title: null, size: "full", ready: true, show: PLAN }],
};
const job = (id: string, machine: string, start: string, end: string) => ({ id, job_code: `LSX-${id}`, machine_name: machine, planned_start: `2026-12-${start}:00:00+07:00`, planned_end: `2026-12-${end}:00:00+07:00`, due_date: "2026-12-31" });
const JOBS = [job("1", "Máy 1", "29T08", "29T12"), job("2", "Máy 2", "30T08", "30T10")];
const PATH = "/api/views/view_plan/methods/move/write";
const WHERE = /view_plan\/blocks/;

function open(more: Route[] = []) {
  window.location.hash = "#/v/view_plan";
  const mock = mockFetch([...more, { path: "/api/me", body: LAN }, { path: "/api/me/menu", body: { ...MENU, views: { ...MENU.views, view_plan: SCREEN } } }, { path: "/api/work/counts", body: { tasks: 0, approvals: 0, notices: 0 } },
    { path: WHERE, body: data(JOBS) }, { path: "/api/ai", body: { off: null, conversations: [] } }]);
  render(<App />);
  return { ...mock, user: userEvent.setup(), writes: () => mock.calls.filter((c) => c.path === PATH).map((c) => c.body as { request_id: string; data: Record<string, unknown> }) };
}

/** jsdom không vẽ nên phải nói mỗi hàng nằm ở đâu: rộng 700 điểm cho 7 ngày, mỗi hàng cao 40. */
function layout() {
  document.querySelectorAll<HTMLElement>(".gantt-row:not(.head) .lane-area").forEach((x, n) => {
    x.getBoundingClientRect = () => ({ left: 0, right: 700, width: 700, top: n * 40, bottom: n * 40 + 39, height: 39, x: 0, y: n * 40, toJSON: () => "" });
  });
}
const drag = (bar: HTMLElement, by: [number, number], pointerType = "mouse") => {
  const from = { clientX: 130, clientY: 10, button: 0, pointerId: 1, pointerType };
  fireEvent.pointerDown(bar, from);
  fireEvent.pointerMove(bar, { ...from, clientX: 130 + by[0], clientY: 10 + by[1] });
  fireEvent.pointerUp(bar, { ...from, clientX: 130 + by[0], clientY: 10 + by[1] });
};

beforeEach(() => { window.location.hash = ""; vi.stubGlobal("scrollTo", vi.fn()); });

test("kéo lệnh sang máy khác và ngày sau, xem lại rồi mới ghi, ghi xong thì tải lại lịch", async () => {
  const { user, writes, calls } = open([{ method: "POST", path: PATH, body: {} }]);
  const bar = await screen.findByRole("img", { name: /^LSX-1/ });
  layout();
  drag(bar, [101, 40]); // 101 điểm là một ngày và 14 phút, làm tròn về mốc 15 phút
  const panel = within(await screen.findByRole("form", { name: "Dời lệnh" }));
  expect(screen.getByRole("heading", { name: "Dời lệnh LSX-1" })).toBeInTheDocument();
  expect(panel.getByLabelText("Máy")).toHaveValue("Máy 2");
  expect(panel.getByLabelText("Bắt đầu")).toHaveValue("2026-12-30T08:15");
  expect(writes()).toHaveLength(0);
  const before = calls.filter((c) => WHERE.test(c.path)).length;
  await user.click(panel.getByRole("button", { name: "Đồng ý, ghi" }));
  expect(await screen.findByText("Dời lệnh LSX-1: đã ghi xong.")).toBeInTheDocument();
  expect(writes()[0].data).toEqual({ job_id: "1", machine_id: "Máy 2", planned_start: "2026-12-30T08:15:00+07:00", seen_start: "2026-12-29T08:00:00+07:00" });
  await waitFor(() => expect(calls.filter((c) => WHERE.test(c.path)).length).toBeGreaterThan(before));
});

test("lệnh đã bắt đầu làm thì không kéo được và không có nút dời", async () => {
  const { user } = open([{ path: WHERE, body: data([{ ...JOBS[0], status: "running" }, { ...JOBS[1], status: "planned" }]) }]);
  const bar = await screen.findByRole("img", { name: /^LSX-1/ });
  layout();
  drag(bar, [101, 40]);
  expect(screen.queryByRole("form", { name: "Dời lệnh" })).toBeNull();
  await user.click(screen.getByText("Xem dạng bảng"));
  expect(screen.getAllByRole("button", { name: "Dời lệnh" })).toHaveLength(1);
});

test("bấm nhầm hay vuốt ngón tay thì không coi là kéo", async () => {
  open();
  const bar = await screen.findByRole("img", { name: /^LSX-1/ });
  layout();
  drag(bar, [2, 1]);
  drag(bar, [200, 0], "touch");
  expect(screen.queryByRole("form", { name: "Dời lệnh" })).toBeNull();
});

test("không dùng chuột thì dời bằng nút ở dạng bảng", async () => {
  const { user, writes } = open([{ method: "POST", path: PATH, body: {} }]);
  await user.click(await screen.findByText("Xem dạng bảng"));
  await user.click(within(screen.getByRole("row", { name: /LSX-2/ })).getByRole("button", { name: "Dời lệnh" }));
  const start = screen.getByLabelText("Bắt đầu");
  expect(start).toHaveValue("2026-12-30T08:00");
  fireEvent.change(start, { target: { value: "2026-12-31T13:30" } });
  await user.click(screen.getByRole("button", { name: "Đồng ý, ghi" }));
  await screen.findByText(/đã ghi xong/);
  expect(writes()[0].data).toMatchObject({ job_id: "2", planned_start: "2026-12-31T13:30:00+07:00", seen_start: "2026-12-30T08:00:00+07:00" });
});

test("mất mạng thì bấm lại vẫn một mã ghi, bị từ chối thì lần sau là mã mới", async () => {
  const answer: Route = { method: "POST", path: PATH, status: 503, body: { detail: "Bận" } };
  const { user, writes } = open([answer]);
  await user.click(await screen.findByText("Xem dạng bảng"));
  await user.click(within(screen.getByRole("row", { name: /LSX-1/ })).getByRole("button", { name: "Dời lệnh" }));
  const send = async (says: RegExp) => { await user.click(screen.getByRole("button", { name: "Đồng ý, ghi" })); await screen.findByText(says); };
  await send(/Bấm lại cũng chỉ ghi một lần/);
  Object.assign(answer, { status: 409, body: { detail: "Lệnh này vừa có người dời" } });
  await send(/vừa có người dời/);
  await send(/vừa có người dời/);
  await waitFor(() => expect(writes()).toHaveLength(3));
  const [a, b, c] = writes().map((w) => w.request_id);
  expect(a).toBe(b);
  expect(c).not.toBe(b);
});

test("nút hỏi AI chỉ điền câu hỏi kèm kỳ đang xem, không tự gửi", async () => {
  const { user, calls } = open();
  await user.click(await screen.findByRole("button", { name: "Hỏi AI về lệnh trễ" }));
  expect(await screen.findByLabelText("Câu hỏi")).toHaveValue("Lệnh nào sẽ xong sau hạn? (Tuần: 28/12/2026 đến 03/01/2027)");
  expect(calls.some((c) => c.path === "/api/ai/ask")).toBe(false);
});

test("xem đề xuất lịch ngay ở hồ sơ rồi mới đồng ý", async () => {
  const moves = { rows: JOBS, more: false, size: "full" as const };
  const run: Run = {
    id: "h9", title: "Xếp lại lịch", status: "running", reason: null, requester: "Lan", org_unit: "Xưởng", started_at: "2026-12-30T03:00:00Z", ended_at: null, waiting: null, input: [], lines: [], approvals: [], can_cancel: true, cancelling: false, can_pretend: false, sample: false,
    tasks: [{ id: "t9", kind: "task", step: "Xem lịch đề xuất", note: null, due_at: null, fields: [], values: {}, needs: [], can_skip: false, unclear: false, notes: ["2 lệnh vẫn xong sau hạn"],
      blocks: [{ ...moves, key: "changes", kind: "table", title: "Các lệnh đổi chỗ", show: { columns: { job_code: { label: "Lệnh", order: 0 } } } }, { ...moves, key: "after", kind: "gantt", title: "Lịch mới", show: PLAN }] }],
  };
  const { user, calls } = open([{ path: "/api/runs/h9", body: run }, { method: "POST", path: /tasks\/t9/, body: {} }]);
  window.location.hash = "#/ho-so/h9";
  const task = within(await screen.findByRole("form", { name: "Xem lịch đề xuất" }));
  expect(task.getByText("2 lệnh vẫn xong sau hạn")).toBeInTheDocument();
  expect(within(task.getByRole("region", { name: "Các lệnh đổi chỗ" })).getByText("LSX-2")).toBeInTheDocument();
  expect(within(task.getByRole("region", { name: "Lịch mới" })).getByRole("img", { name: /^LSX-1/ })).not.toHaveClass("movable");
  expect(task.getByText(/Không đồng ý thì bấm “Hủy hồ sơ”/)).toBeInTheDocument();
  await user.click(task.getByRole("button", { name: "Đồng ý, đi tiếp" }));
  await waitFor(() => expect(calls.some((c) => c.method === "POST" && /tasks\/t9/.test(c.path))).toBe(true));
});
