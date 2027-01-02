import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import type { SiteOut } from "../api";
import { ADMIN, business, CATALOG, mockFetch } from "../testing";
import { BusinessDetail } from "./BusinessDetail";
import { CreateBusiness } from "./CreateBusiness";
import { Site } from "./Site";

const NEW: SiteOut = {
  address: "https://viec.duc-anh.vn", joined: false, connected: false, seen_at: null,
  agent: { version: "", disk_free_gb: null, disk_total_gb: null, memory_free_gb: null, memory_total_gb: null, last_export_at: null, export_problem: null },
};
const LIVE: SiteOut = {
  ...NEW, joined: true, connected: true, seen_at: "2027-01-02T03:00:00Z",
  agent: { version: "0.19.0", disk_free_gb: 120.5, disk_total_gb: 200, memory_free_gb: 3.2, memory_total_gb: 8, last_export_at: "2027-01-02T01:00:00Z", export_problem: null },
};
const COMMAND = "curl -fsSL https://studio.vn/api/site/install.sh | sudo sh -s -- ma-cai";
const draft = (site: SiteOut, status = "draft") => business({ status, server: "khach-duc-anh", site });

beforeEach(() => vi.unstubAllGlobals());

test("chưa cài: nói phải cài trước, và đưa lệnh cài dùng một lần", async () => {
  const { calls } = mockFetch([{ method: "POST", path: "/api/businesses/duc-anh/site/install", status: 201, body: { command: COMMAND, expires_at: "2027-01-03T03:00:00Z" } }]);
  render(<Site business={draft(NEW)} site={NEW} onChange={() => {}} />);
  expect(screen.getByText("Chưa cài")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Lấy lệnh cài" }));
  expect(await screen.findByLabelText("Lệnh cài")).toHaveTextContent(COMMAND);
  expect(screen.getByText(/khóa khôi phục một lần duy nhất/)).toBeInTheDocument();
  expect(calls).toHaveLength(1);
});

test("đang kết nối: thấy ổ đĩa, RAM và lần sao lưu", () => {
  render(<Site business={draft(LIVE, "running")} site={LIVE} onChange={() => {}} />);
  expect(screen.getByText("Đang kết nối")).toBeInTheDocument();
  expect(screen.getByText("120,5 / 200 GB")).toBeInTheDocument();
  expect(screen.queryByText(/sắp đầy/)).not.toBeInTheDocument();
});

test("sao lưu hỏng hoặc ổ sắp đầy thì nói rõ", () => {
  const bad = { ...LIVE, agent: { ...LIVE.agent, disk_free_gb: 3, export_problem: "No space left" } };
  render(<Site business={draft(bad, "running")} site={bad} onChange={() => {}} />);
  expect(screen.getByText(/No space left/)).toBeInTheDocument();
  expect(screen.getByText(/sắp đầy/)).toBeInTheDocument();
});

test("đổi địa chỉ", async () => {
  const onChange = vi.fn();
  const { calls } = mockFetch([{ method: "PUT", path: "/api/businesses/duc-anh/site/address", body: LIVE }]);
  render(<Site business={draft(LIVE, "running")} site={LIVE} onChange={onChange} />);
  await userEvent.click(screen.getByRole("button", { name: "Đổi địa chỉ" }));
  const box = screen.getByLabelText("Địa chỉ mới");
  await userEvent.clear(box);
  await userEvent.type(box, "https://moi.vn");
  await userEvent.click(screen.getByRole("button", { name: "Lưu địa chỉ" }));
  await vi.waitFor(() => expect(onChange).toHaveBeenCalled());
  expect(calls[0].body).toEqual({ address: "https://moi.vn" });
});

test("trang doanh nghiệp nói ngay khi server của khách mất kết nối", async () => {
  mockFetch([{ path: "/api/businesses/duc-anh", body: draft({ ...LIVE, connected: false }, "running") }]);
  render(<BusinessDetail slug="duc-anh" me={ADMIN} />);
  expect(await screen.findByText(/đang không kết nối tới Studio/)).toBeInTheDocument();
  expect(screen.getByText(/Mất kết nối từ/)).toBeInTheDocument();
});

test("tạo doanh nghiệp trên server của khách", async () => {
  const { calls } = mockFetch([
    { path: "/api/catalog", body: CATALOG }, { path: "/api/templates", body: [] },
    { path: "/api/servers", body: [{ key: "a", name: "A", country: "VN", is_default: true }, { key: "b", name: "B", country: "VN", is_default: false }] },
    { method: "POST", path: "/api/businesses", status: 201, body: draft(NEW) },
  ]);
  const onCreated = vi.fn();
  render(<CreateBusiness onCreated={onCreated} />);
  await userEvent.click(await screen.findByLabelText("Bán buôn"));
  await userEvent.click(screen.getByLabelText("Kho"));
  await userEvent.type(screen.getByLabelText("Tên doanh nghiệp"), "Đức Anh");
  expect(screen.getByLabelText("Server")).toBeInTheDocument();
  await userEvent.click(screen.getByLabelText("Server của khách"));
  expect(screen.queryByLabelText("Server")).not.toBeInTheDocument();
  await userEvent.type(screen.getByLabelText(/Địa chỉ trang/), "https://viec.duc-anh.vn");
  await userEvent.click(screen.getByLabelText("Server này đặt tại Việt Nam"));
  await userEvent.click(screen.getByRole("button", { name: "Tạo doanh nghiệp" }));
  await vi.waitFor(() => expect(onCreated).toHaveBeenCalledWith("duc-anh"));
  const sent = calls.find((c) => c.method === "POST")!.body as Record<string, unknown>;
  expect(sent.site).toEqual({ address: "https://viec.duc-anh.vn", in_vietnam: true });
  expect(sent).not.toHaveProperty("server");
});
