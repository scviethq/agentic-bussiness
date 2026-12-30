import { expect, test } from "vitest";
import { ticks } from "./blocks/Chart";
import { compact, shift, show } from "./format";

test("chỗ trống không thành số 0", () => {
  expect([show(null, "money"), show(0, "money"), show(undefined), show("la", "date")]).toEqual(["–", "0 ₫", "–", "la"]);
  expect([show("2026-12-31", "date"), show("2026-12-31T18:00:00Z", "datetime"), show("done", "status"), show("Đã giao", "status")])
    .toEqual(["31/12/2026", "01:00 01/01/2027", "Đã xong", "Đã giao"]);
});

test("kỳ trước, kỳ sau", () => {
  expect(shift(["2026-12-28", "2027-01-03"], -1)).toEqual(["2026-12-21", "2026-12-27"]);
  expect(shift(["2026-12-01", "2026-12-31"], 1)).toEqual(["2027-01-01", "2027-01-31"]);
  expect(shift(["2027-01-01", "2027-03-31"], -1)).toEqual(["2026-10-01", "2026-12-31"]);
});

test("trục và số viết gọn", () => {
  expect(ticks(0, 99)).toEqual([0, 25, 50, 75, 100]);
  expect(ticks(-10, 30)).toEqual([-10, 0, 10, 20, 30]);
  expect(ticks(0, 0)[0]).toBe(0);
  expect([compact(1.25e9), compact(320e6), compact(950)]).toEqual(["1,3 tỷ", "320 tr", "950"]);
});
