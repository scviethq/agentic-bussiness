import { render, screen } from "@testing-library/react";
import { business, mockFetch } from "../testing";
import { Timetable } from "./Timetable";

const PATH = "/api/businesses/duc-anh/schedule";
const open = (body: unknown) => { mockFetch([{ path: PATH, body }]); render(<Timetable business={business({ status: "running" })} />); };

test("lần tới, việc chờ AI, và các lần đã qua", async () => {
  open({ available: true, reason: null, state: {
    duties: [
      { duty_id: "a", name: "Nhắc nạp file công nợ", role: "Kế toán trưởng", next_at: "2026-12-31T00:30:00Z", waiting_for: null, units_differ: true },
      { duty_id: "b", name: "Rà công nợ", role: "Kế toán trưởng", next_at: "2027-01-04T01:00:00Z", waiting_for: "ai", units_differ: false }],
    past: [
      { duty_id: "a", name: "Nhắc nạp file công nợ", unit: "Công ty Thương mại", planned_at: "2026-12-30T00:30:00Z", run_id: "x", status: "done", skipped_reason: null },
      { duty_id: "a", name: "Nhắc nạp file công nợ", unit: "Công ty Sản xuất", planned_at: "2026-12-29T00:30:00Z", run_id: null, status: null, skipped_reason: "Chưa có ai giữ vai trò Kế toán trưởng" }],
  } });
  expect((await screen.findByText("Nhắc nạp file công nợ")).closest("tr")).toHaveTextContent("07:30 31/12/2026Có đơn vị đặt giờ riêng");
  const ai = screen.getByText("Rà công nợ").closest("tr");
  expect(ai).toHaveTextContent("Chờ AI, chưa tự chạy");
  expect(ai).not.toHaveTextContent("2027");
  expect(screen.getByText("Hoàn tất")).toBeInTheDocument();
  expect(screen.getByText("Không chạy: Chưa có ai giữ vai trò Kế toán trưởng")).toBeInTheDocument();
});

test("bản chạy chưa có lịch thì không hiện", async () => {
  open({ available: false, reason: "Hãy bấm Nâng cấp trước", state: null });
  await new Promise((r) => setTimeout(r, 0));
  expect(screen.queryByRole("heading")).toBeNull();
});
