import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { Change, Comparison, Doc } from "../../api";
import { mockFetch } from "../../testing";
import { TemplatePage } from "./TemplatePage";

const URL_ = "/api/businesses/tap-hoa/template";
const FOLLOWING = { key: "ban-le", name: "Bán lẻ", version: 1, latest: 1 };
const number = (after: string): Change => ({ section: "params", name: "Mức chi", kind: "changed", details: [{ where: "Mặc định", before: "2", after }], more: 0 });
const BASE: Comparison = { revision: 4, following: FOLLOWING, todo: ["Chọn phần mềm nguồn"], update: null, parts: [
  { section: "params", key: "owner_from", name: "Mức chi", state: "changed", locked: false, change: number("3") },
  { section: "views", key: "view_stock", name: "Tra kho", state: "removed", locked: false, change: { section: "views", name: "Tra kho", kind: "removed", details: [], more: 0 } },
  { section: "org_units", key: "ou_3", name: "Cửa hàng 3", state: "added", locked: false, change: { section: "org_units", name: "Cửa hàng 3", kind: "added", details: [], more: 0 } },
  { section: "rules", key: "rule_spend", name: "Duyệt chi", state: "same", locked: true, change: null }] };

function open(data: Comparison, after: Comparison = BASE) {
  const { calls } = mockFetch([{ path: URL_, body: data }, { method: "PUT", path: URL_, body: after }, { method: "POST", path: `${URL_}/reset`, body: after }, { method: "POST", path: `${URL_}/upgrade`, body: after },
    { path: "/api/templates", body: [{ key: "ban-le", version: 1, name: "Bán lẻ", description: "Vài cửa hàng", origin: "Rút từ bản ví dụ", todo: [] }] }]);
  const reload = vi.fn();
  render(<TemplatePage slug="tap-hoa" draft={{ doc: {} as Doc, findings: [], busy: false, save: async () => null, reload }} />);
  return { user: userEvent.setup(), reload, sent: () => calls.filter((c) => c.method !== "GET").map((c) => c.body) };
}

test("chỉ ra từng chỗ khác mẫu, và lấy lại được theo mẫu", async () => {
  const { user, sent, reload } = open(BASE);
  expect(await screen.findByText(/1 phần giống mẫu, 3 phần khác/)).toBeInTheDocument();
  expect(within(screen.getByRole("group", { name: "Đã sửa khác mẫu" })).getByText("Sửa tham số: Mức chi")).toBeInTheDocument();
  expect(within(screen.getByRole("group", { name: "Doanh nghiệp tự thêm" })).queryByRole("button")).toBeNull();
  expect(screen.getByText("Duyệt chi (mẫu khóa, không sửa được)")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Thêm lại từ mẫu: Tra kho" }));
  expect(sent()).toEqual([{ revision: 4, parts: [{ section: "views", key: "view_stock" }] }]);
  expect(reload).toHaveBeenCalled();
});

test("lên bản mẫu mới: hai bên cùng đổi thì phải chọn xong mới bấm được", async () => {
  const { user, sent } = open({ ...BASE, update: { version: 2, notes: ["Mức chi lên 5"], steps: [
    { section: "params", key: "owner_from", name: "Mức chi", kind: "ask", theirs: number("5"), mine: number("3"), both: false },
    { section: "rules", key: "rule_x", name: "Quy tắc", kind: "take", theirs: { section: "rules", name: "Quy tắc", kind: "added", details: [], more: 0 }, mine: null, both: false }] } });
  const box = within(await screen.findByRole("region", { name: "Mẫu có bản 2" }));
  const go = box.getByRole("button", { name: "Lên bản 2" });
  expect(go).toBeDisabled();
  expect(box.queryByLabelText("Gộp cả hai")).toBeNull();
  await user.click(box.getByLabelText("Giữ của doanh nghiệp"));
  await user.click(go);
  expect(sent()).toEqual([{ revision: 4, version: 2, choices: [{ section: "params", key: "owner_from", choice: "mine" }] }]);
});

test("chưa theo mẫu nào thì gắn vào để so, còn thay cả bản nháp phải hỏi lại", async () => {
  const { user, sent } = open({ revision: 1, following: null, todo: [], parts: [], update: null });
  await screen.findByRole("option", { name: "Bán lẻ" });
  await user.selectOptions(screen.getByLabelText("Mẫu ngành"), "ban-le");
  await user.click(screen.getByRole("button", { name: "Thay bản nháp bằng mẫu" }));
  expect(sent()).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Để nguyên" }));
  await user.click(screen.getByRole("button", { name: "Gắn vào để so" }));
  expect(sent()).toEqual([{ revision: 1, key: "ban-le", replace: false }]);
});

test("thôi theo mẫu cũng hỏi lại", async () => {
  const { user, sent } = open(BASE);
  await user.click(await screen.findByRole("button", { name: "Thôi theo mẫu" }));
  expect(sent()).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Thôi theo mẫu" }));
  expect(sent()).toEqual([{ revision: 4, key: null }]);
});
