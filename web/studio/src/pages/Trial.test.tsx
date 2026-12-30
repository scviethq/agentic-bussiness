import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { LAN, OFFER, business, mockFetch, type Route } from "../testing";
import { BusinessDetail } from "./BusinessDetail";

const URL_ = "/api/businesses/duc-anh";
const DONE = { status: "done", lines: [
  { at: "2026-12-29T03:00:01Z", step: "Xét chiết khấu", text: "Quy tắc “Thẩm quyền”, bản phát hành số 1: cần Trưởng phòng duyệt" },
  { at: "2026-12-29T03:00:02Z", step: null, text: "Hồ sơ hoàn tất" }] };

async function open(offer: unknown, more: Route[] = []) {
  const mock = mockFetch([{ path: URL_, body: business({ status: "running" }) }, { path: `${URL_}/trial`, body: offer }, ...more]);
  render(<BusinessDetail slug="duc-anh" me={LAN} />);
  const section = within(await screen.findByRole("region", { name: "Chạy thử" }));
  return { ...mock, section, user: userEvent.setup() };
}
const posted = (calls: { method: string; path: string; body?: unknown }[]) => calls.filter((c) => c.method === "POST").map((c) => c.body);

test("nhập chiết khấu, bấm chạy, đọc từng bước", async () => {
  const { calls, section, user } = await open(OFFER, [{ method: "POST", path: `${URL_}/trial`, body: DONE }]);
  expect(await section.findByText(/Dữ liệu thử, không phải của khách/)).toBeInTheDocument();
  await user.type(section.getByLabelText("Chiết khấu (%)"), "6");
  await user.click(section.getByRole("button", { name: "Chạy thử" }));
  expect(posted(calls)).toEqual([{ workflow_id: "wf_quick_order", values: { discount: 6 } }]);
  expect(await section.findByText("Hoàn tất")).toBeInTheDocument();
  expect(section.getAllByRole("listitem").map((x) => x.textContent)).toEqual([
    "10:00:01Xét chiết khấu: Quy tắc “Thẩm quyền”, bản phát hành số 1: cần Trưởng phòng duyệt", "10:00:02Hồ sơ hoàn tất"]);
});

test("đổi luồng thì đổi ô; ô để trống không gửi; 0 vẫn gửi", async () => {
  const { calls, section, user } = await open(OFFER, [{ method: "POST", path: `${URL_}/trial`, body: DONE }]);
  await user.selectOptions(await section.findByLabelText("Luồng"), "Đề nghị chi tiền");
  await user.type(section.getByLabelText("Số tiền (đồng)"), "0");
  await user.click(section.getByLabelText("Gấp"));
  await user.click(section.getByRole("button", { name: "Chạy thử" }));
  expect(posted(calls)).toEqual([{ workflow_id: "wf_spend", values: { amount: 0, urgent: true } }]);
});

test("chưa chạy thử được thì nói vì sao", async () => {
  const { section } = await open({ available: false, reason: "Hãy bấm Nâng cấp trước", flows: OFFER.flows });
  expect(await section.findByText("Hãy bấm Nâng cấp trước")).toBeInTheDocument();
  expect(section.queryByRole("button")).toBeNull();
});

test("bản chạy từ chối thì hiện lý do", async () => {
  const { section, user } = await open(OFFER, [{ method: "POST", path: `${URL_}/trial`, status: 503, body: { detail: "Chưa chạy thử được. Bộ máy chưa lên" } }]);
  await user.type(await section.findByLabelText("Chiết khấu (%)"), "6");
  await user.click(section.getByRole("button", { name: "Chạy thử" }));
  expect(await section.findByRole("alert")).toHaveTextContent("Bộ máy chưa lên");
});

test("hồ sơ bị hủy thì không ghi là hoàn tất", async () => {
  const { section, user } = await open(OFFER, [{ method: "POST", path: `${URL_}/trial`, body: { ...DONE, status: "cancelled" } }]);
  await user.type(await section.findByLabelText("Chiết khấu (%)"), "6");
  await user.click(section.getByRole("button", { name: "Chạy thử" }));
  expect(await section.findByText("Không chạy tới cuối được, đã hủy")).toBeInTheDocument();
});

test("công nợ lấy từ file thì phải ghi mã khách có trong file", async () => {
  const { calls, section, user } = await open({ ...OFFER, customer_from_file: true }, [{ method: "POST", path: `${URL_}/trial`, body: DONE }]);
  await user.type(await section.findByLabelText("Chiết khấu (%)"), "6");
  await user.type(section.getByLabelText(/Mã khách trong file công nợ/), "DL-01");
  await user.click(section.getByRole("button", { name: "Chạy thử" }));
  expect(posted(calls)).toEqual([{ workflow_id: "wf_quick_order", values: { discount: 6 }, customer_id: "DL-01" }]);
});
