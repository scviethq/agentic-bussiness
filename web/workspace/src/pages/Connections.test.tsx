import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { Connection } from "../api";
import { mockFetch } from "../testing";
import { Connections } from "./Connections";

const NONE: Connection = { system_id: "sys_3", name: "Bán buôn", platform: "Odoo", way: "odoo", holds: ["Đơn hàng"], url: null, database: null, login: null, key_set_at: null, key_lost: false, write_on: false, can_hold_orders: true, check: null };
const DONE: Connection = {
  ...NONE, url: "https://odoo.example.vn", database: "cty", login: "doc@example.vn", key_set_at: "2026-12-30T03:00:00Z",
  check: { at: "2026-12-30T03:00:00Z", version: 19, reason: null, can_write: true, items: [{ label: "Đơn hàng", reason: null, missing: ["Ngày giao"] }, { label: "Lịch thăm", reason: "Tài khoản Odoo này chưa được xem loại dữ liệu này", missing: [] }] },
};
const LATER: Connection = { ...NONE, system_id: "sys_1", name: "Tài chính", platform: "Oracle NetSuite", way: "later", holds: [] };

test("khai kết nối, thấy kết quả thử, và khóa không còn trên trang", async () => {
  const user = userEvent.setup();
  const { calls } = mockFetch([{ path: "/api/connections", body: [LATER, NONE] }, { method: "PUT", path: "/api/connections/sys_3", body: [LATER, DONE] }]);
  const { container } = render(<Connections />);
  expect(await screen.findByText("Bản này chưa nối được phần mềm này.")).toBeInTheDocument();
  await user.type(screen.getByLabelText("Địa chỉ Odoo"), "https://odoo.example.vn");
  await user.type(screen.getByLabelText("Tên database"), "cty");
  await user.type(screen.getByLabelText("Tên đăng nhập"), "doc@example.vn");
  await user.type(screen.getByLabelText("Khóa API"), "khoa-bi-mat");
  await user.click(screen.getByRole("button", { name: "Lưu và kiểm tra" }));
  const result = await screen.findByRole("status");
  expect(calls.at(-1)!.body).toEqual({ url: "https://odoo.example.vn", database: "cty", login: "doc@example.vn", key: "khoa-bi-mat" });
  expect(within(result).getByText("Đã nối Odoo 19")).toBeInTheDocument();
  expect(result).toHaveTextContent("Đơn hàng: đọc được, không có: Ngày giao");
  expect(result).toHaveTextContent("chưa được xem loại dữ liệu này");
  expect(container.innerHTML).not.toContain("khoa-bi-mat");
});

test("bật ghi thì hỏi lại trước, bật rồi tắt được", async () => {
  const user = userEvent.setup();
  const { calls } = mockFetch([{ path: "/api/connections", body: [DONE] }, { method: "POST", path: "/api/connections/sys_3/write", body: [{ ...DONE, write_on: true }] }]);
  render(<Connections />);
  await user.click(await screen.findByRole("button", { name: "Cho tạo đơn" }));
  expect(calls.length).toBe(1);
  expect(screen.getByRole("group", { name: "Xác nhận cho ghi" })).toHaveTextContent("xác nhận thật trong Odoo");
  await user.click(screen.getByRole("button", { name: "Bật ghi" }));
  expect(calls.at(-1)!.body).toEqual({ on: true });
  await user.click(await screen.findByRole("button", { name: "Tắt ghi" }));
  expect(calls.at(-1)!.body).toEqual({ on: false });
});

test("phần mềm không giữ đơn bán thì không có công tắc ghi", async () => {
  mockFetch([{ path: "/api/connections", body: [{ ...DONE, can_hold_orders: false }] }]);
  render(<Connections />);
  expect(await screen.findByRole("button", { name: "Kiểm tra lại" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Cho tạo đơn" })).toBeNull();
});

test("sửa địa chỉ thì phải nhập lại khóa; ngắt thì hỏi lại", async () => {
  const user = userEvent.setup();
  const { calls } = mockFetch([{ path: "/api/connections", body: [DONE] }, { method: "DELETE", path: "/api/connections/sys_3", body: [NONE] }]);
  render(<Connections />);
  await user.click(await screen.findByRole("button", { name: "Sửa" }));
  expect(screen.getByLabelText("Khóa API")).not.toBeRequired();
  await user.type(screen.getByLabelText("Địa chỉ Odoo"), "2");
  expect(screen.getByLabelText("Khóa API")).toBeRequired();
  await user.click(screen.getByRole("button", { name: "Thôi" }));
  await user.click(screen.getByRole("button", { name: "Ngắt kết nối" }));
  expect(calls.length).toBe(1);
  await user.click(screen.getByRole("button", { name: "Ngắt" }));
  expect(await screen.findByLabelText("Địa chỉ Odoo")).toHaveValue("");
});

test("khóa không đọc được sau khi khôi phục", async () => {
  mockFetch([{ path: "/api/connections", body: [{ ...DONE, key_lost: true }] }]);
  render(<Connections />);
  expect(await screen.findByRole("alert")).toHaveTextContent("nhập lại khóa API");
  expect(screen.getByLabelText("Khóa API")).toBeRequired();
});
