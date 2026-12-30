import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { BlockSpec, Row, Show } from "../api";
import { Body } from "./Body";
import { lanes } from "./Gantt";

const draw = (kind: string, show: Show, rows: Row[], range?: [string, string]) =>
  render(<Body spec={{ key: "b", kind, title: null, size: "full", show, ready: true } as BlockSpec} data={{ rows, more: false }} range={range} />);

test("so khớp chỉ hiện dòng cần xem, nói thiếu ở bên nào", async () => {
  const show: Show = { match: { ref: { left: "reference", right: "code" } }, values: { amount: { label: "Số tiền", left: "amount", right: "amount" } }, left_label: "Ngân hàng", right_label: "Phiếu thu" };
  draw("compare", show, [
    { left: { reference: "PT-1", amount: 90 }, right: { code: "PT-1", amount: 100 }, off: ["amount"], state: "differs" },
    { left: { reference: "CK", amount: 40 }, right: null, off: [], state: "left_only" },
    { left: { reference: "PT-2", amount: 5 }, right: { code: "PT-2", amount: 5 }, off: [], state: "same" }]);
  expect(screen.getByText("Lệch số")).toBeInTheDocument();
  expect(screen.getByText("Thiếu ở Phiếu thu")).toBeInTheDocument();
  expect(screen.queryByText("Khớp")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Xem cả dòng đã khớp" }));
  expect(screen.getByText("Khớp")).toBeInTheDocument();
});

test("lịch máy báo việc trễ hạn và việc chồng giờ", () => {
  const job = (id: string, m: string, a: string, b: string, due: string) => ({ id, m, a: `2026-12-${a}:00:00+07:00`, b: `2026-12-${b}:00:00+07:00`, due, s: "running" });
  draw("gantt", { row: "m", title: "id", start: "a", end: "b", status: "s", due: "due" }, [
    job("L1", "Máy 1", "28T08", "28T12", "2026-12-30"), job("L2", "Máy 1", "28T10", "29T10", "2026-12-28"), job("L3", "Máy 2", "29T08", "29T09", "2026-12-29")], ["2026-12-28", "2027-01-03"]);
  expect(screen.getByText("1 việc xong sau hạn, 2 việc chồng giờ nhau")).toBeInTheDocument();
  expect(screen.getByRole("img", { name: /^L2\..*Xong sau hạn\. Chồng giờ/ })).toBeInTheDocument();
  expect(screen.getByRole("img", { name: /^L3/ }).getAttribute("aria-label")).not.toContain("hạn.");
});

test("hai việc nối nhau dùng chung một tầng", () => {
  const got = lanes([{ row: {}, from: 0, to: 5, late: false }, { row: {}, from: 5, to: 9, late: false }, { row: {}, from: 8, to: 10, late: false }]);
  expect(got.map((x) => [x.lane, x.clash])).toEqual([[0, false], [0, true], [1, true]]);
});

test("bảng cột giữ đúng thứ tự cột, trạng thái lạ nằm cuối", () => {
  draw("board", { column: "s", title: "code", column_order: ["waiting", "done"], fields: { d: { label: "Hạn", format: "date", order: 0 } } }, [{ s: "lạ", code: "L9", d: null }, { s: "done", code: "L1", d: "2026-12-30" }]);
  expect(screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"))).toEqual(["Đang chờ", "Đã xong", "lạ"]);
  expect(within(screen.getByRole("region", { name: "Đã xong" })).getByText("30/12/2026")).toBeInTheDocument();
});

test("một hồ sơ: trường trống là gạch ngang", () => {
  draw("record", { fields: { b: { label: "Hạn mức", format: "money", order: 1 }, a: { label: "Tên", order: 0 } } }, [{ a: "Đại lý X", b: null }]);
  expect(screen.getAllByRole("term").map((t) => t.textContent)).toEqual(["Tên", "Hạn mức"]);
  expect(screen.getByText("–")).toBeInTheDocument();
});
